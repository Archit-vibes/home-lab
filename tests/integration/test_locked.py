"""Without a live session nothing is done, changed or told, on any route or message type (R-068, R-191, D-009)."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, suppress
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from websockets.exceptions import ConnectionClosed

from core.auth import pin
from core.auth.sessions import COOKIE, session_id
from core.config import ROOT
from core.context import iso_utc
from tests.integration.harness import PIN, WAIT, Server, Socket, wait_until

LOCKED = {"error": {"code": "locked", "message": "Unlock first."}}
EXEMPT = {("GET", "/api/health"), ("GET", "/api/auth/status"), ("POST", "/api/auth/face"), ("POST", "/api/auth/pin")}
EXEMPT |= {("GET", "/api/skills/google/callback")}  # a single-use state guards it (tests/google)
ACCOUNTS = "/api/skills/google/accounts"
SMART = "/api/skills/smarthome"


class Tab:
    """A browser tab with a session of its own."""

    def __init__(self, server: Server) -> None:
        self.server = server
        self.http = server.anonymous()
        assert self.http.post("/api/auth/pin", json={"pin": PIN}).status_code == 200
        self.token = self.http.cookies[COOKIE]

    def close(self) -> None:
        self.http.close()

    def socket(self) -> Socket:
        return socket_with(self.server, self.token)

    def live_until(self, moment: datetime) -> None:
        with closing(sqlite3.connect(self.server.data_dir / "jarvis.db", timeout=WAIT)) as database, database:
            changed = database.execute(
                "UPDATE sessions SET expires_at = ? WHERE id = ?", (iso_utc(moment), session_id(self.token))
            )
            assert changed.rowcount == 1

    def expire(self) -> None:
        self.live_until(datetime.now(UTC) - timedelta(seconds=2))

    def lock(self) -> None:
        assert self.http.post("/api/auth/lock").status_code == 200


def socket_with(server: Server, token: str | None) -> Socket:
    return server.socket(session=False, headers={"Cookie": f"{COOKIE}={token}"} if token else None)


@pytest.fixture
def tab(shared: Server) -> Iterator[Tab]:
    with closing(Tab(shared)) as found:
        yield found


def no_session(tab: Tab) -> None:
    return None


def expired(tab: Tab) -> str:
    tab.expire()
    return tab.token


def ended(tab: Tab) -> str:
    tab.lock()
    return tab.token


def made_up(tab: Tab) -> str:
    return secrets.token_urlsafe(32)


def stored_id(tab: Tab) -> str:
    """What the database, or a copy of it, holds."""
    return session_id(tab.token)


WITHOUT = pytest.mark.parametrize("cookie", [no_session, expired, ended, made_up, stored_id])


def requests(server: Server, question: str) -> list[tuple[tuple[str, str], str, dict[str, Any]]]:
    """(route, path, what to send), each a request that a live session gets through."""
    ((command,),) = server.rows("SELECT id FROM commands WHERE phrase = 'who answers'")
    ((device,),) = server.rows("SELECT id FROM devices")
    enrolment = "/api/enroll/{id}"
    phrase = {"phrase": "jot {text}", "skill": "notes", "action": "add"}
    jpeg = {"content": b"\xff\xd8\xff\xd9", "headers": {"Content-Type": "image/jpeg", "X-Source": "phone"}}
    change = {"json": {"enabled": False}}
    new_device = {"json": {"name": "lamp", "entity_id": "light.lamp"}}
    one = "/api/commands/{command_id}"
    return [
        (("POST", "/api/confirm"), "", {"json": {"id": question, "answer": "yes"}}),
        (("POST", "/api/command"), "", {"json": {"text": "note stranger"}}),
        (("GET", "/api/personalities"), "", {}),
        (("PUT", "/api/personalities/active"), "", {"json": {"id": "yuki"}}),
        (("GET", "/api/personalities/{id}/avatar"), "/api/personalities/yuki/avatar", {}),
        (("GET", "/api/history"), "", {}),
        (("GET", "/api/actions"), "", {}),
        (("GET", "/api/commands"), "", {}),
        (("POST", "/api/commands"), "", {"json": phrase}),
        (("PATCH", one), f"/api/commands/{command}", change),
        (("DELETE", one), f"/api/commands/{command}", {}),
        (("GET", "/api/stats"), "", {}),
        (("POST", "/api/enroll"), "", {"json": {"kind": "voice", "pin": PIN}}),
        (("POST", f"{enrolment}/sample"), "/api/enroll/x/sample", jpeg),
        (("POST", f"{enrolment}/finish"), "/api/enroll/x/finish", {}),
        (("DELETE", enrolment), "/api/enroll/x", {}),
        (("GET", "/api/enroll/voice/prompts"), "", {}),
        (("GET", "/api/skills/lab/runs"), "", {}),
        (("GET", ACCOUNTS), "", {}),
        (("POST", ACCOUNTS), "", {"json": {"name": "college", "client_id": "a", "client_secret": "b"}}),
        (("PATCH", f"{ACCOUNTS}/{{slot}}"), f"{ACCOUNTS}/env", {"json": {"name": "other"}}),
        (("DELETE", f"{ACCOUNTS}/{{slot}}"), f"{ACCOUNTS}/env", {}),
        (("POST", f"{ACCOUNTS}/{{slot}}/signin"), f"{ACCOUNTS}/env/signin", {}),
        (("GET", "/api/skills/notes/items"), "", {}),
        (("POST", "/api/skills/briefing/due"), "", {}),
        (("POST", "/api/skills/briefing/audio"), "", {}),
        (("GET", "/api/skills/reminders/items"), "", {}),
        (("DELETE", "/api/skills/reminders/items/{id}"), "/api/skills/reminders/items/1", {}),
        (("GET", "/api/notices/locked"), "", {}),
        (("PUT", "/api/notices/locked"), "", {"json": {"on": False}}),
        (("GET", f"{SMART}/devices"), "", {}),
        (("GET", f"{SMART}/entities"), "", {}),
        (("POST", f"{SMART}/devices"), "", new_device),
        (("DELETE", f"{SMART}/devices/{{device_id}}"), f"{SMART}/devices/{device}", {}),
        (("POST", "/api/auth/lock"), "", {}),  # last: it ends the session
    ]


def link_a_device(server: Server) -> None:
    with closing(sqlite3.connect(server.data_dir / "jarvis.db", timeout=WAIT)) as database, database:
        database.execute(
            "INSERT INTO devices (name, name_key, home_assistant_id) VALUES ('lamp', 'lamp', 'light.old_lamp')"
        )


@WITHOUT
def test_every_route_refuses_and_changes_nothing(shared: Server, tab: Tab, cookie: Callable[[Tab], str | None]) -> None:
    link_a_device(shared)
    shared.say("note secret MARKER")
    with closing(Tab(shared)) as owner, shared.anonymous() as stranger:
        question = owner.http.post("/api/command", json={"text": "launch rocket"}).json()["confirm"]["id"]
        asked = requests(shared, question)
        routes = {(method, path) for method, path in json.loads(shared.routes_file.read_text(encoding="utf-8"))}
        assert {route for route, _, _ in asked} == routes - EXEMPT, "a route is missing here, or is newly exempt"
        assert routes >= EXEMPT
        if token := cookie(tab):
            stranger.cookies.set(COOKIE, token)
        before = shared.tables()
        for (method, route), path, sent in asked:
            response = stranger.request(method, path or route, **sent)
            assert (response.status_code, response.json()) == (401, LOCKED), (method, route)
            assert "set-cookie" not in response.headers
        for path in ("/api", "/api/", "/api/nothing", "/api/skills/none/x", "/api//history", "/api/history/"):
            response = stranger.get(path)
            assert (response.status_code, response.json()) == (401, LOCKED), path
        assert shared.tables() == before
        assert stranger.get("/api/auth/status").json()["unlocked"] is False
        # The same requests with a session get past the check, so it was the session that was missing.
        for (method, route), path, sent in asked:
            response = owner.http.request(method, path or route, **sent)
            assert response.status_code in (200, 400, 404, 503), (method, route, response.text)
            assert "That request is not valid." not in response.text, (method, route)
        assert shared.runs("rocket") == ["launched"]
        assert shared.notes() == ["secret MARKER", "stranger"]
        assert shared.rows("SELECT * FROM devices") == []
        assert owner.http.get("/api/history").json() == LOCKED


CLIP: dict[str, Any] = {"type": "clip.start", "id": "m", "mime": "audio/webm", "source": "phone"}
AUDIO = b"x" * 100
MESSAGES: dict[str, dict[str, Any] | bytes] = {
    "text": {"type": "text", "id": "m", "text": "note stranger"},
    "confirm": {"type": "confirm", "id": "m", "confirm_id": "", "answer": "yes"},
    "clip.start": CLIP,
    "clip.end": {"type": "clip.end", "id": "m"},
    "clip.cancel": {"type": "clip.cancel", "id": "m"},
    "ping": {"type": "ping"},
    "audio": AUDIO,
    "nonsense": {"type": "nonsense", "id": "m"},
}


def test_the_message_types_below_are_all_there_are() -> None:
    source = (ROOT / "core" / "ws.py").read_text(encoding="utf-8")
    known = set(re.findall(r'(?:case \{"type": |get\("type"\) == )"([^"]+)"', source))
    assert known == set(MESSAGES) - {"audio", "nonsense"}


def frame(name: str, question: str) -> str | bytes:
    message = MESSAGES[name]
    if isinstance(message, bytes):
        return message
    return json.dumps({**message, "confirm_id": question} if name == "confirm" else message)


@WITHOUT
def test_the_socket_refuses_every_message_type(shared: Server, tab: Tab, cookie: Callable[[Tab], str | None]) -> None:
    question = shared.say("launch rocket")["confirm"]["id"]
    token = cookie(tab)
    before = shared.tables()
    for name in MESSAGES:
        page = socket_with(shared, token)
        with suppress(ConnectionClosed):  # it may be closed already
            page.connection.send(frame(name, question))
        assert page.close_code() == 4401, name  # and nothing was sent before it
    assert shared.tables() == before


@pytest.mark.parametrize("end", [Tab.expire, Tab.lock])
@pytest.mark.parametrize("name", MESSAGES)
def test_an_open_socket_takes_no_message_once_its_session_ended(
    shared: Server, tab: Tab, name: str, end: Callable[[Tab], None]
) -> None:
    page = tab.socket()
    question = page.ask("c1", "launch rocket")["confirm"]["id"]
    if name in ("clip.end", "clip.cancel", "audio"):
        page.connection.send(json.dumps(CLIP))
        page.connection.send(AUDIO)
        assert page.alive()  # the clip was taken
    # The session is extended after the answer has gone; a request that follows is served after that write.
    assert tab.http.get("/api/personalities").status_code == 200
    end(tab)
    before = shared.tables()
    page.connection.send(frame(name, question))
    assert page.receive() == {"type": "locked"}
    assert page.close_code() == 4401
    assert shared.tables() == before
    assert shared.runs("rocket") == []


def test_an_answer_that_comes_after_the_session_ended_is_not_sent(shared: Server, tab: Tab) -> None:
    page = tab.socket()
    page.say("slow", "slow job")
    shared.reached("job")
    tab.lock()
    shared.open("job")
    assert page.receive() == {"type": "locked"}
    assert page.close_code() == 4401
    assert shared.runs("job") == ["began", "ended"]


def open_until_soon(server: Server) -> tuple[Socket, Socket]:
    """Two sockets of a session with a few seconds left. More on a slow machine, so that both open in time."""
    for seconds in (5, 25):
        with closing(Tab(server)) as tab:
            tab.live_until(datetime.now(UTC) + timedelta(seconds=seconds))
            pages = tab.socket(), tab.socket()
        with suppress(ConnectionClosed):
            if all(page.alive() for page in pages):
                return pages
    raise AssertionError("the sockets could not be opened within 25 s")


def test_open_sockets_are_locked_when_the_time_runs_out(shared: Server) -> None:
    """R-191: nobody touches the page. A slow command is under way on one of them."""
    idle, busy = open_until_soon(shared)
    busy.say("slow", "slow job")
    shared.reached("job")
    for page in (idle, busy):
        assert page.receive() == {"type": "locked"}
        assert page.close_code() == 4401
    shared.open("job")
    wait_until(lambda: "slow job" in [row[0] for row in shared.history()], "the command had finished")


def test_the_session_ended_by_a_new_pin_is_refused(server: Server) -> None:
    """D-046, with the real command's own function on a running server."""
    page = server.socket()
    assert page.alive()
    pin.store(server.data_dir, "135790", 6)
    page.say("c1", "note stranger")
    assert page.receive() == {"type": "locked"}
    assert page.close_code() == 4401
    assert server.http.get("/api/history").json() == LOCKED
    with server.anonymous() as stranger:
        assert stranger.post("/api/auth/pin", json={"pin": PIN}).status_code == 401
    assert server.notes() == []
