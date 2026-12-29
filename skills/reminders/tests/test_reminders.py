"""Reminders against the mock Google: passed with a test service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core.app import create_app
from core.auth import notice_keys, pin
from core.auth.sessions import COOKIE
from tests.fakes.app import PIN, FakeClock, local_client, query, running, say, settings_for
from tests.fakes.google_app import google_app
from tests.fakes.google_server import MockGoogle

HEADERS = {"Origin": "http://127.0.0.1:8000", "Host": "127.0.0.1:8000"}
CALL = "remind me to call mom at 5 pm"  # asked on Friday 1 January 2027 at 10:00
TO_FIVE = 7 * 3600


def add(client: TestClient, command: str = CALL) -> dict[str, Any]:
    asked = say(client, command)
    assert asked["status"] == "confirm", asked
    body: dict[str, Any] = client.post("/api/confirm", json={"id": asked["confirm"]["id"], "answer": "yes"}).json()
    return body


def connect(client: TestClient) -> Any:
    return client.websocket_connect("/api/notices/ws", headers=HEADERS)


def unlock(client: TestClient) -> str:
    """Unlock as a browser does, keeping both cookies. Gives the long-lived one."""
    client.cookies.clear()
    response = client.post("/api/auth/pin", json={"pin": PIN})
    session, key = response.cookies[COOKIE], response.cookies[notice_keys.COOKIE]
    client.cookies.clear()  # set again with no domain, so that the socket's test address gets them too
    client.cookies.set(COOKIE, session)
    client.cookies.set(notice_keys.COOKIE, key)
    return str(key)


def told(socket: Any) -> str:
    """The text of the next notice. No voice is loaded, so its end follows at once."""
    notice = socket.receive_json()
    assert socket.receive_json() == {"type": "notice.end", "id": notice["id"]}
    return str(notice["text"])


def events(google: MockGoogle) -> list[dict[str, Any]]:
    return list(google.state.events["primary"].values())


def nothing_more(socket: Any) -> None:
    """The next thing to arrive is the ping, so no notice was waiting."""
    assert socket.receive_json() == {"type": "ping"}


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.notices.LOOK_SECONDS", 0.05)
    monkeypatch.setattr("core.notices.PING_SECONDS", 0.3)


@pytest.mark.parametrize(
    ("command", "question"),
    [
        (CALL, "Remind you to “call mom” today, Friday 1 January, at 5 PM?"),
        ("remind me to stretch at 9 am", "Remind you to “stretch” tomorrow, Saturday 2 January, at 9 AM?"),
        ("remind me to pay rent on monday at 9 am", "Remind you to “pay rent” on Monday 4 January at 9 AM?"),
        ("remind me to call mom today at 5 pm", "Remind you to “call mom” today, Friday 1 January, at 5 PM?"),
        ("remind me to sit in five minutes", "Remind you to “sit” today, Friday 1 January, at 10:05 AM?"),
        ("remind me to sit in 2 hours", "Remind you to “sit” today, Friday 1 January, at 12 PM?"),
    ],
)
def test_the_wordings(tmp_path: Path, command: str, question: str) -> None:
    with running(tmp_path) as client:
        assert say(client, command)["reply"] == question


def test_add_list_and_cancel_only_its_own_event(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_event("Keep me", "2027-01-01T17:00:00+05:30")
        assert add(client)["reply"] == "I'll remind you to “call mom” today at 5 PM. It is in your calendar too."
        event = events(google)[1]
        assert event["summary"] == "call mom"
        assert event["start"]["dateTime"] == "2027-01-01T17:00:00+05:30"
        assert event["reminders"] == {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": 0}, {"method": "email", "minutes": 0}],
        }
        assert say(client, "what are my reminders")["reply"] == "You have 1 reminder.\nToday at 5 PM: call mom"
        assert add(client, "cancel my last reminder")["reply"] == "Cancelled the reminder “call mom”."
        assert [e["status"] for e in events(google)] == ["confirmed", "cancelled"]
        assert say(client, "what are my reminders")["reply"] == "You have no reminders coming."


@pytest.mark.parametrize("signed_in", [True, False])
def test_google_down_or_not_set_up_keeps_the_reminder(tmp_path: Path, signed_in: bool) -> None:
    with google_app(tmp_path, signed_in=signed_in) as (client, google):
        google.fault("POST /calendar", "forbidden")
        assert add(client)["reply"].endswith("you will only hear it on an open Jarvis page.")
        assert query(client, "SELECT text, event_id FROM reminders") == [{"text": "call mom", "event_id": None}]


def test_due_once_to_open_pages_and_missed_ones_after_a_restart(tmp_path: Path) -> None:
    clock = FakeClock()
    with running(tmp_path, clock) as client:
        add(client)
        with connect(client) as socket:
            nothing_more(socket)  # not before it is due
            clock.advance(TO_FIVE)
            assert told(socket) == "Reminder: call mom"
            nothing_more(socket)
        clock.advance(120)
        with connect(client) as socket:  # a page opened later: somebody has had it
            nothing_more(socket)
        add(client, "remind me to water plants in 1 minute")
    clock.advance(3600)  # due while nothing was running
    with running(tmp_path, clock) as client:
        with connect(client) as socket:
            assert told(socket) == "Reminder from today at 5:03 PM: water plants"
            nothing_more(socket)
        with connect(client) as socket:
            nothing_more(socket)


def test_a_waiting_question_survives_a_due_notice(tmp_path: Path) -> None:
    clock = FakeClock()
    with running(tmp_path, clock) as client:
        add(client, "remind me to sit in 1 minute")
        with client.websocket_connect("/api/ws", headers=HEADERS) as main, connect(client) as notices:
            clock.advance(59)
            main.send_json({"type": "text", "id": "c1", "text": CALL})
            asked = main.receive_json()
            assert asked["status"] == "confirm"
            clock.advance(1)  # the reminder falls due while the question waits
            while notices.receive_json()["type"] == "ping":
                pass
            main.send_json({"type": "confirm", "id": "c2", "confirm_id": asked["confirm"]["id"], "answer": "yes"})
            while (answer := main.receive_json())["type"] != "result":
                pass
            assert answer["status"] == "ok"


def test_the_locked_key_receives_due_notices_and_nothing_else(tmp_path: Path) -> None:
    clock = FakeClock()
    with running(tmp_path, clock) as client:
        add(client)
        add(client, "remind me to old news in 1 minute")
        key = unlock(client)
        client.post("/api/auth/lock")
        client.cookies.clear()
        clock.advance(3600)  # the second is long past: not for a locked page
        client.cookies.set(notice_keys.COOKIE, key)
        for path in ("/api/skills/reminders/items", "/api/notices/locked", "/api/history", "/api/personalities"):
            assert client.get(path).status_code == 401, path
        assert client.post("/api/command", json={"text": CALL}).status_code == 401
        client.cookies.set(COOKIE, key)  # nor is it a session
        assert client.get("/api/history").status_code == 401
        del client.cookies[COOKIE]
        with client.websocket_connect("/api/ws", headers=HEADERS) as main, pytest.raises(WebSocketDisconnect):
            main.receive_json()
        with connect(client) as socket:
            nothing_more(socket)
            clock.advance(TO_FIVE - 3600)
            assert told(socket) == "Reminder: call mom"


@pytest.mark.parametrize("case", ["never unlocked", "switched off", "PIN changed"])
def test_who_gets_nothing_on_a_locked_page(tmp_path: Path, case: str) -> None:
    with local_client(create_app(settings_for(tmp_path), clock=FakeClock())) as client:
        key = unlock(client)
        with connect(client):  # accepted while unlocked
            pass
        if case == "switched off":
            assert client.put("/api/notices/locked", json={"on": False}).json() == {"on": False}
        if case == "PIN changed":
            pin.store(client.app.state.settings.data_dir, PIN, 6)  # type: ignore[attr-defined]
        client.post("/api/auth/lock")
        client.cookies.clear()
        if case != "never unlocked":
            client.cookies.set(notice_keys.COOKIE, key)
        with connect(client) as socket, pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
        assert closed.value.code == 4401


def test_with_two_accounts_the_question_names_the_default(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):

        async def second_account() -> None:
            await client.app.state.db.execute(  # type: ignore[attr-defined]
                "INSERT INTO google_accounts (slot, name, also, is_default) VALUES ('s1', 'college', '[]', 0)"
            )

        assert client.portal is not None
        client.portal.call(second_account)
        asked = say(client, CALL)
        assert asked["reply"].endswith("at 5 PM? It goes to your main calendar.")
        client.post("/api/confirm", json={"id": asked["confirm"]["id"], "answer": "yes"})
        assert events(google)[0]["summary"] == "call mom"
