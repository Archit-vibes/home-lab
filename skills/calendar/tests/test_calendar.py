"""Calendar against the mock Google: passed with a test service."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from core.config import Config
from tests.fakes.app import FakeClock, history, say
from tests.fakes.google_app import google_app, google_env
from tests.fakes.google_server import MockGoogle

TODAY, TOMORROW = "what's on my calendar today", "what's on my calendar tomorrow"
ADD = "add dentist on friday at 5 pm"  # asked on Friday 1 January 2027 at 10:00, so this is today
INSERT = "POST /calendar"
CONFIG = Config(outbound_timeout_s=1.0)


def tap(client: Any, asked: dict[str, Any]) -> Any:
    """The Yes button: over plain HTTP a bare "yes" answers nothing, only the question's id does (D-064)."""
    return client.post("/api/confirm", json={"id": asked["confirm"]["id"], "answer": "yes"})


def yes(client: Any, command: str = ADD) -> dict[str, Any]:
    asked = say(client, command)
    assert asked["status"] == "confirm"
    body: dict[str, Any] = tap(client, asked).json()
    return body


def events(google: MockGoogle) -> list[dict[str, Any]]:
    return list(google.state.events["primary"].values())


def inserts(google: MockGoogle) -> int:
    return sum(method == "POST" for method, _, _ in google.requests("/calendar/"))


def test_today_lists_only_what_starts_today_or_covers_it(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        add = google.state.add_event
        add("Dinner", "2027-01-01T19:30:00+05:30")
        add("Standup", "2027-01-01T09:00:00+05:30")
        add("Over from yesterday", "2026-12-31T23:00:00+05:30", "2027-01-01T01:00:00+05:30")  # AC-03
        add("Late tonight", "2027-01-01T23:30:00+05:30", "2027-01-02T00:30:00+05:30")
        add("Midnight", "2027-01-02T00:00:00+05:30")
        add("Holiday", "2027-01-01")
        add("Trip", "2026-12-30", "2027-01-03")
        add("Yesterday only", "2026-12-31", "2027-01-01")
        add("Tomorrow only", "2027-01-02", "2027-01-03")
        add("In UTC", "2026-12-31T19:00:00+00:00")  # 00:30 today here
        result = say(client, TODAY)
        assert (result["status"], result["action"]) == ("ok", "calendar.today")
        assert result["reply"].split("\n") == [
            "You have 6 events today.",
            "All day: Trip",
            "All day: Holiday",
            "12:30 AM: In UTC",
            "9 AM: Standup",
            "7:30 PM: Dinner",
            "11:30 PM: Late tonight",
        ]
        asked = google.requests("/calendar/")[-1][2]
        assert asked["singleEvents"] == ["true"]
        assert asked["orderBy"] == ["startTime"]
        assert asked["timeMin"] == ["2027-01-01T00:00:00+05:30"]
        assert asked["timeMax"] == ["2027-01-02T00:00:00+05:30"]


def test_tomorrow(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_event("Tonight", "2027-01-01T23:30:00+05:30")
        google.state.add_event("Brunch", "2027-01-02T11:00:00+05:30")
        google.state.add_event("Day after", "2027-01-03T00:00:00+05:30")
        assert say(client, TOMORROW)["reply"] == "You have 1 event tomorrow.\n11 AM: Brunch"


def test_nothing_and_each_read_asks_again(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        assert say(client, TODAY)["reply"] == "You have nothing on your calendar today."
        google.state.add_event("New", "2027-01-01T15:00:00+05:30")
        assert "3 PM: New" in say(client, TODAY)["reply"]  # R-115: nothing is copied


def test_many_events_are_paged_and_the_reply_is_bounded(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        for number in range(260):
            google.state.add_event(f"E{number}", "2027-01-01T15:00:00+05:30")
        reply = say(client, TODAY)["reply"].split("\n")
        assert (reply[0], reply[-1], len(reply)) == ("You have 260 events today.", "And 240 more.", 22)
        assert len(google.requests("/calendar/")) == 2


def test_odd_events(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_event(None, "2027-01-01T10:00:00+05:30")
        google.state.add_event("x" * 5000, "2027-01-01T11:00:00+05:30")
        google.state.add_event("two\nlines", "2027-01-01T12:00:00+05:30")
        broken = google.state.add_event("broken", "2027-01-01T13:00:00+05:30")
        reply = say(client, TODAY)["reply"]
        assert "10 AM: (no title)" in reply and "12 PM: two lines" in reply
        assert max(len(line) for line in reply.split("\n")) < 220
        google.state.events["primary"][broken]["start"] = {"dateTime": "2027-01-01T13:00:00"}  # no offset
        assert say(client, TODAY)["reply"].endswith("I couldn't read 1 of the events.")


@pytest.mark.parametrize(
    ("kind", "reply"),
    [
        ("500", "Google has a problem right now (error 500)."),
        ("forbidden", "Google refused that request (error 403)."),
        ("html", "Google sent an answer I couldn't read."),
        ("empty", "Google sent an answer I couldn't read."),
        ("half", "I couldn't reach Google."),
        ("drop", "I couldn't reach Google."),
        ("slow", "Google is not responding."),
    ],
)
def test_a_read_that_fails(tmp_path: Path, kind: str, reply: str) -> None:
    with google_app(tmp_path, config=CONFIG) as (client, google):
        google.fault("GET /calendar", kind)
        result = say(client, TODAY)
        assert (result["status"], result["reply"]) == ("error", reply)
        assert len(google.requests("/calendar/")) == 1


@pytest.mark.parametrize("command", [TODAY, ADD])
def test_offline(tmp_path: Path, command: str) -> None:
    with google_app(tmp_path) as (client, google):
        client.app.state.settings.env["JARVIS_GOOGLE_BASE_URL"] = "http://127.0.0.1:1"  # type: ignore[attr-defined]
        result = say(client, command) if command == TODAY else yes(client)
        expected = "I couldn't reach Google." + ("" if command == TODAY else " Nothing was saved.")
        assert (result["status"], result["reply"]) == ("error", expected)
        assert say(client, "note still works")["status"] == "ok"
        assert not events(google)


def test_add_asks_first_and_saves_once_on_yes(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        asked = say(client, "add Lunch on the Lawn, with Sam! on friday at 5 pm")
        assert asked["status"] == "confirm"
        assert asked["reply"] == (  # AC-10
            "Add “Lunch on the Lawn, with Sam!” on Friday 1 January 2027 at 5 PM, "
            "for 60 minutes, to your main calendar?"
        )
        assert inserts(google) == 0
        done = tap(client, asked).json()
        assert (done["status"], done["reply"]) == (
            "ok",
            "Added “Lunch on the Lawn, with Sam!” on Friday 1 January 2027 at 5 PM.",
        )
        (event,) = events(google)
        assert event["summary"] == "Lunch on the Lawn, with Sam!"
        assert event["start"] == {"dateTime": "2027-01-01T17:00:00+05:30", "timeZone": "Asia/Kolkata"}
        assert event["end"] == {"dateTime": "2027-01-01T18:00:00+05:30", "timeZone": "Asia/Kolkata"}
        assert say(client, "yes")["reply"] == "There is nothing to confirm."
        assert inserts(google) == 1


@pytest.mark.parametrize("answer", ["no", "maybe", "what time is it"])
def test_anything_but_yes_saves_nothing(tmp_path: Path, answer: str) -> None:
    with google_app(tmp_path) as (client, google):
        asked = say(client, ADD)
        say(client, answer)
        assert tap(client, asked).status_code == 404
        assert inserts(google) == 0


@pytest.mark.parametrize("day_time", ["someday at 5 pm", "30 February at 5 pm", "friday at 25:00", "friday at 5"])
def test_unclear_day_or_time_saves_nothing(tmp_path: Path, day_time: str) -> None:
    with google_app(tmp_path) as (client, google):
        assert say(client, f"add dentist on {day_time}")["status"] == "error"
        assert say(client, "yes")["status"] == "unknown"
        assert not google.requests()


@pytest.mark.parametrize(
    ("zone", "command", "said"),
    [
        ("Europe/London", "on 28 march at 1:30 am", "1:30 AM on Sunday 28 March 2027"),
        ("Europe/London", "on 28 march at 1 am", "1 AM on Sunday 28 March 2027"),
        ("America/New_York", "on 14 march at 2:59 am", "2:59 AM on Sunday 14 March 2027"),
    ],
)
def test_a_time_the_clocks_skip_is_refused_before_the_question(
    tmp_path: Path, zone: str, command: str, said: str
) -> None:
    """BL-48."""
    with google_app(tmp_path, clock=FakeClock(timezone=zone)) as (client, google):
        result = say(client, f"add night train {command}")
        assert (result["status"], result["confirm"]) == ("error", None)
        assert result["reply"] == f"There is no {said}: the clocks skip it. Nothing was saved. Say another time."
        assert say(client, "yes")["status"] == "unknown"
        assert not google.requests()
        assert "Calendar event." in [row["result"] for row in history(client)]


@pytest.mark.parametrize(
    ("command", "start"),
    [
        ("on 28 march at 12:59 am", "2027-03-28T00:59:00+00:00"),
        ("on 28 march at 2 am", "2027-03-28T02:00:00+01:00"),
        ("on 31 october at 1:30 am", "2027-10-31T01:30:00+01:00"),  # occurs twice: the first of the two
    ],
)
def test_times_around_a_clock_change_are_saved_once(tmp_path: Path, command: str, start: str) -> None:
    with google_app(tmp_path, clock=FakeClock(timezone="Europe/London")) as (client, google):
        for _ in range(2):
            assert yes(client, f"add night train {command}")["status"] == "ok"
        (event,) = events(google)
        assert event["start"] == {"dateTime": start, "timeZone": "Europe/London"}


def test_a_config_length_and_calendar(tmp_path: Path) -> None:
    config = Config(skills={"calendar": {"calendar_id": "family@example.com", "event_minutes": 90}})
    with google_app(tmp_path, config=config) as (client, google):
        google.state.events["family@example.com"] = {}
        asked = say(client, ADD)
        assert "for 90 minutes, to the calendar set in the settings?" in asked["reply"]
        assert tap(client, asked).json()["status"] == "ok"
        (event,) = google.state.events["family@example.com"].values()
        assert event["end"]["dateTime"] == "2027-01-01T18:30:00+05:30"


def test_the_same_event_twice_is_saved_once(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        assert yes(client)["status"] == "ok"
        assert yes(client)["status"] == "ok"
        assert len(events(google)) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"summary": "dentist moved"},
        {"start": {"dateTime": "2027-01-01T18:00:00+05:30"}},
        {"status": "cancelled"},
    ],
    ids=["renamed", "moved", "deleted"],
)
def test_409_counts_only_for_the_same_live_event(tmp_path: Path, change: dict[str, Any]) -> None:
    """BL-04: the event holding the id is no longer the one asked for, so another is made."""
    with google_app(tmp_path) as (client, google):
        yes(client)
        (first,) = events(google)
        first.update(change)
        assert yes(client)["status"] == "ok"
        assert len(events(google)) == 2
        assert events(google)[1]["summary"] == "dentist"


def test_deleted_and_added_again_is_not_duplicated_by_a_retry(tmp_path: Path) -> None:
    """BL-05: the fallback ids are made from n, so a retry finds the copy it made before."""
    with google_app(tmp_path) as (client, google):
        yes(client)
        events(google)[0]["status"] = "cancelled"
        yes(client)
        yes(client)
        assert [event["status"] for event in events(google)] == ["cancelled", "confirmed"]
        events(google)[1]["status"] = "cancelled"
        yes(client)
        yes(client)
        assert [event["status"] for event in events(google)] == ["cancelled", "cancelled", "confirmed"]


@pytest.mark.parametrize("kind", ["lost_reply", "slow", "500", "html", "empty", "half", "drop"])
def test_a_save_that_cannot_be_confirmed(tmp_path: Path, kind: str) -> None:
    with google_app(tmp_path, config=CONFIG) as (client, google):
        google.fault(INSERT, kind, times=1, seconds=3)
        result = yes(client)
        assert result["status"] == "error"
        assert result["reply"].startswith("I couldn't confirm that it was saved.")
        assert yes(client)["status"] == "ok"  # R-133: the retry sends the same id
        assert len(events(google)) == 1


def test_a_409_that_cannot_be_read_back(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        yes(client)
        google.fault("GET /calendar", "500")
        assert yes(client)["reply"].startswith("I couldn't confirm")
        assert len(events(google)) == 1


def test_an_insert_that_is_refused(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.fault(INSERT, "forbidden")
        assert yes(client)["reply"] == "Google refused that request (error 403)."


@pytest.mark.parametrize("command", [TODAY, ADD])
def test_not_signed_in(tmp_path: Path, command: str) -> None:
    with google_app(tmp_path, signed_in=False) as (client, google):
        result = say(client, command)
        assert result["status"] == "error" and result["confirm"] is None
        assert result["reply"] == "Google is not signed in yet: run python -m integrations.google.signin"
        assert not google.requests()


def test_without_client_credentials_the_skill_is_not_set_up(tmp_path: Path) -> None:
    with google_app(tmp_path, env={}) as (client, _):
        assert say(client, TODAY)["reply"] == (
            "calendar is not set up yet: JARVIS_GOOGLE_CLIENT_ID, JARVIS_GOOGLE_CLIENT_SECRET missing."
        )


@pytest.mark.parametrize("section", [{"calendar_id": ""}, {"event_minutes": 0}, {"event_minutes": True}])
def test_bad_settings(tmp_path: Path, section: dict[str, Any]) -> None:
    with google_app(tmp_path, config=Config(skills={"calendar": section})) as (client, _):
        assert say(client, TODAY)["reply"].startswith("calendar is not set up: ")


def test_outside_text_is_only_read_out_and_never_kept(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """R-136, R-151, R-152."""
    caplog.set_level(logging.DEBUG)
    with google_app(tmp_path) as (client, google):
        google.state.add_event("yes", "2027-01-01T15:00:00+05:30")
        say(client, "add marker-new on friday at 5 pm")
        assert "3 PM: yes" in say(client, TODAY)["reply"]  # read out; it also cancelled the question
        assert inserts(google) == 0
        yes(client, "add marker-new on friday at 5 pm")
        google.fault("GET /calendar", "500")
        say(client, TODAY)
        kept = str(history(client))
        assert "marker-new" not in kept and "3 PM" not in kept
        assert {row["result"] for row in history(client) if row["action"] == "calendar.today"} == {
            "Read today's calendar."
        }
    for secret in ("marker-new", "access-", "refresh-", google_env("")["JARVIS_GOOGLE_CLIENT_SECRET"]):
        assert secret not in caplog.text
