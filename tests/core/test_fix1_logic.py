"""Wave 1 fix round 1: BL-33, BL-34, BL-35, BL-36 (D-053), BL-37 (D-055) and AC-16 (D-054)."""

import logging
import sqlite3
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.matcher.daytime import DayTimeError, parse_day, parse_time
from core.skills.api import Confirmation
from core.skills.events import run_event
from core.skills.manifest import Event
from tests.fakes.app import FakeClock, history, local_client, query, say, session_of, settings_for
from tests.fakes.demo_skill import calls, with_demo
from tests.fakes.page import PAGE, on_screen, say_on_page


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()  # Friday 1 January 2027, 10:00 local


@pytest.fixture
def client(tmp_path: Path, clock: FakeClock) -> Iterator[TestClient]:
    app = create_app(settings_for(tmp_path, skills_dir=with_demo(tmp_path)), clock=clock)
    with local_client(app, raise_server_exceptions=False) as running:
        yield running


def tap(client: TestClient, confirm_id: str, answer: str = "yes") -> dict[str, Any]:
    response = client.post("/api/confirm", json={"id": confirm_id, "answer": answer})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def notes(client: TestClient) -> list[str]:
    return [row["text"] for row in query(client, "SELECT text FROM notes ORDER BY id")]


def replace_function(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, name: str, function: Callable[..., Any]
) -> None:
    """One function of the demo skill, where the running app holds it."""
    functions = client.app.state.skills._skills["demo"].functions  # type: ignore[attr-defined]
    monkeypatch.setitem(functions, name, function)


def break_history(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every history write fails as a locked database does; other writes work."""
    db = client.app.state.db  # type: ignore[attr-defined]
    execute = db.execute

    async def failing(sql: str, params: Any = ()) -> Any:
        if "INTO history" in sql:
            raise sqlite3.OperationalError("database is locked: marker-error")
        return await execute(sql, params)

    monkeypatch.setattr(db, "execute", failing)


# BL-33


def test_an_action_that_ran_is_reported_although_history_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    break_history(client, monkeypatch)
    with caplog.at_level(logging.INFO, "jarvis"):
        result = say(client, "note marker-milk")
    assert (result["status"], result["reply"]) == ("ok", "Noted.")
    assert notes(client) == ["marker-milk"]
    assert "history_failed action=notes.add status=ok error_type=OperationalError" in caplog.text
    assert "marker-" not in caplog.text


def test_a_question_is_still_shown_and_answered_when_history_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    break_history(client, monkeypatch)
    asked = say(client, "launch rocket")
    assert asked["status"] == "confirm"
    assert tap(client, asked["confirm"]["id"])["reply"] == "Launched."
    assert calls() == [("launch",)]


def test_a_failed_action_stays_an_error_when_history_fails(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    break_history(client, monkeypatch)
    result = say(client, "explode now")
    assert (result["status"], result["reply"]) == ("error", "Something went wrong with the demo skill.")


def test_an_event_does_not_fail_when_history_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    break_history(client, monkeypatch)
    state = client.app.state  # type: ignore[attr-defined]
    event = Event(name="peek", every_seconds=30)
    assert client.portal is not None
    with caplog.at_level(logging.INFO, "jarvis"):
        client.portal.call(run_event, state.skills, state.personalities, state.db, state.clock, "demo", event)
    assert "history_failed action=demo.peek status=ok" in caplog.text
    assert "marker-" not in caplog.text


# BL-34


@pytest.mark.parametrize("text", [r"note a \ud800 b", r"note \ud83d", r"\udc00", r"what time is it \udc00"])
def test_text_with_half_a_character_is_a_bad_request(client: TestClient, text: str) -> None:
    response = client.post(
        "/api/command", content=f'{{"text": "{text}"}}', headers={"Content-Type": "application/json"}
    )
    assert (response.status_code, response.json()["error"]["code"]) == (400, "bad_request")
    assert notes(client) == []
    assert history(client) == []


def test_history_takes_half_a_character_from_any_input_path(client: TestClient) -> None:
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def run() -> str:
        result = await pipeline.run_text("zzz \ud800", source="typed", session=session_of(client))
        return str(result.status)

    assert client.portal is not None
    assert client.portal.call(run) == "unknown"
    assert history(client)[0]["heard_text"] == "zzz \ufffd"


def test_a_reply_with_half_a_character_can_still_be_sent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def peek(ctx: Any) -> str:
        return "secret answer \ud83d"  # as an outside service may hand it over

    replace_function(client, monkeypatch, "peek", peek)
    result = say(client, "peek at secrets")
    assert (result["status"], result["reply"]) == ("ok", "secret answer \ufffd")


# BL-35


@pytest.mark.parametrize("how", ["tap", "typed"])
def test_a_yes_after_the_time_has_passed_runs_nothing(client: TestClient, clock: FakeClock, how: str) -> None:
    clock.moment += timedelta(seconds=50)
    asked = say_on_page(client, "plan x today at 10:01 am")
    clock.advance(20)
    result = tap(client, asked["confirm"]["id"]) if how == "tap" else say_on_page(client, "yes")
    assert (result["status"], result["reply"]) == ("error", "That time has already passed.")
    assert calls() == []
    assert say_on_page(client, "yes")["reply"] == "There is nothing to confirm."
    assert history(client)[1]["heard_text"] == "plan {event} on {day} at {time}"


def test_a_spoken_yes_after_the_time_has_passed_runs_nothing(client: TestClient, clock: FakeClock) -> None:
    clock.moment += timedelta(seconds=50)
    say_on_page(client, "plan x today at 10:01 am")
    clock.advance(20)
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def run() -> str:
        result = await pipeline.run_text(
            "yes",
            source="voice",
            session=session_of(client),
            link=PAGE,
            shown=on_screen(client),
            speech_seconds=3,
            recorded_at=clock.utcnow(),
        )
        return str(result.reply)

    assert client.portal is not None
    assert client.portal.call(run) == "That time has already passed."
    assert calls() == []


def test_a_passed_time_is_refused_even_when_the_question_replaced_the_arguments(
    client: TestClient, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def confirm_plan(ctx: Any, event: str, day: date, time: time) -> Any:
        return Confirmation("Sure?", {"event": event, "day": day, "time": time.replace(hour=23)})

    replace_function(client, monkeypatch, "confirm_plan", confirm_plan)
    clock.moment += timedelta(seconds=50)
    asked = say(client, "plan x today at 10:01 am")
    assert asked["reply"] == "Sure?"  # the replacement asked, with a later time
    clock.advance(20)
    assert tap(client, asked["confirm"]["id"])["status"] == "error"
    assert calls() == []


def test_no_still_cancels_after_the_time_has_passed(client: TestClient, clock: FakeClock) -> None:
    clock.moment += timedelta(seconds=50)
    asked = say(client, "plan x today at 10:01 am")
    clock.advance(20)
    assert tap(client, asked["confirm"]["id"], "no")["status"] == "cancelled"


def test_a_yes_before_the_time_runs(client: TestClient, clock: FakeClock) -> None:
    asked = say(client, "plan x today at 10:01 am")
    clock.advance(30)
    assert tap(client, asked["confirm"]["id"])["status"] == "ok"
    assert calls() == [("plan", "x", date(2027, 1, 1), time(10, 1))]


# BL-36 (D-053)


@pytest.mark.parametrize(
    "text",
    ["write own books", "write town planning is hard", "wrote down the address", "plam x on monday at 5 pm"],
)
def test_near_fixed_words_before_free_text_only_suggest(client: TestClient, text: str) -> None:
    result = say(client, text)
    assert result["status"] == "suggestion"
    assert result["confirm"] is None
    assert notes(client) == []
    assert calls() == []


def test_phrases_without_free_text_still_allow_a_small_typo(client: TestClient) -> None:
    assert say(client, "tunr desk light on")["status"] == "ok"
    assert say(client, "raed my last note")["action"] == "notes.read_latest"


# BL-37 (D-055)

NOW = datetime(2027, 1, 1, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("5th March", date(2027, 3, 5)),
        ("March 5th", date(2027, 3, 5)),
        ("1st march", date(2027, 3, 1)),
        ("march 2nd", date(2027, 3, 2)),
        ("3rd March", date(2027, 3, 3)),
        ("11th March", date(2027, 3, 11)),
        ("22nd March", date(2027, 3, 22)),
    ],
)
def test_ordinal_days(text: str, day: date) -> None:
    assert parse_day(text, NOW.date(), None, NOW) == day


@pytest.mark.parametrize("text", ["5st March", "March 1th", "11st March", "32nd March", "5th", "th March"])
def test_wrong_ordinals_are_refused(text: str) -> None:
    with pytest.raises(DayTimeError):
        parse_day(text, NOW.date(), None, NOW)


@pytest.mark.parametrize(
    ("text", "found"),
    [("12 noon", time(12)), ("5.30 pm", time(17, 30)), ("5.30 p.m.", time(17, 30)), ("11.05am", time(11, 5))],
)
def test_more_times(text: str, found: time) -> None:
    assert parse_time(text) == found


@pytest.mark.parametrize("text", ["11 noon", "5.3 pm", "5.75 pm", "17.30 pm"])
def test_wrong_forms_of_the_new_times_are_refused(text: str) -> None:
    with pytest.raises(DayTimeError):
        parse_time(text)


def test_the_new_forms_run_as_commands(client: TestClient) -> None:
    asked = say(client, "plan x on March 5th at 5.30 pm")
    tap(client, asked["confirm"]["id"])
    assert calls() == [("plan", "x", date(2027, 3, 5), time(17, 30))]


@pytest.mark.parametrize("day", ["friday", "Monday"])
def test_next_weekday_asks_what_is_meant(client: TestClient, day: str) -> None:
    result = say(client, f"plan x on next {day} at 5 pm")
    assert (result["status"], result["confirm"]) == ("error", None)
    assert result["reply"] == (
        f"“Next {day.title()}” can mean two dates. Say “{day.title()}” for the coming one, or a date like 5 March."
    )


# AC-16 (D-054)


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ("note ... and then", "... and then"),
        ("note - buy milk", "- buy milk"),
        ("note: - buy milk", "- buy milk"),
        ("note: buy milk", "buy milk"),
        ("note, ... and then", "... and then"),
    ],
)
def test_marks_that_stand_apart_are_kept(client: TestClient, said: str, kept: str) -> None:
    say(client, said)
    assert notes(client) == [kept]


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ("plan and then ... on monday at 5 pm", "and then ..."),
        ("plan lunch - on monday at 5 pm", "lunch -"),
        ("plan lunch , on monday at 5 pm", "lunch ,"),
        ("plan lunch, on monday at 5 pm", "lunch"),
        ("plan lunch - , on monday at 5 pm", "lunch - ,"),
        ("plan lunch -on monday at 5 pm", "lunch"),
    ],
)
def test_marks_before_the_next_fixed_word(client: TestClient, said: str, kept: str) -> None:
    asked = say(client, said)
    tap(client, asked["confirm"]["id"])
    assert calls()[0][1] == kept


def test_a_name_still_loses_a_dash_that_stands_apart(client: TestClient) -> None:
    say(client, "turn - desk light - on")
    assert calls() == [("on", "desk light")]
