from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.matcher import BadArgs, Match, Matcher, Suggestion
from core.matcher.daytime import DayTimeError, parse_day, parse_time
from core.matcher.phrases import parse, validate
from tests.fakes.app import local_client, settings_for
from tests.fakes.demo_skill import with_demo

ZONE = ZoneInfo("Asia/Kolkata")
NOW = datetime(2027, 1, 1, 10, 0, tzinfo=ZONE)  # a Friday


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    tmp_path: Path = tmp_path_factory.mktemp("matcher")
    with local_client(create_app(settings_for(tmp_path, skills_dir=with_demo(tmp_path)))) as running:
        yield running


@pytest.fixture
def matcher(client: TestClient) -> Matcher:
    found: Matcher = client.app.state.matcher  # type: ignore[attr-defined]
    return found


def outcome(matcher: Matcher, text: str) -> tuple[str, str, dict[str, Any]] | str | None:
    """What runs, or the phrase suggested, or None."""
    result = matcher.match(text, NOW)
    if isinstance(result, Match):
        return result.skill, result.action, result.args
    if isinstance(result, Suggestion):
        return result.phrase
    assert result is None, result
    return None


# The fixed list the cutoffs are tuned on (R-017, D-018).
RIGHT = [
    ("what time is it", "clock", "time", {}),
    ("WHAT TIME IS IT?", "clock", "time", {}),
    ("What's the date.", "clock", "date", {}),
    ("what\u2019s the date", "clock", "date", {}),
    ("what is the date", "clock", "date", {}),
    ("Read, my last note!", "notes", "read_latest", {}),
    ("raed my last note", "notes", "read_latest", {}),
    ("read my notes", "notes", "read_recent", {}),
    ("read my note", "notes", "read_recent", {}),
    ("Turn desk light off.", "demo", "switch_off", {"name": "desk light"}),
    ("turn desk light on", "demo", "switch_on", {"name": "desk light"}),
    ("tunr desk light on", "demo", "switch_on", {"name": "desk light"}),
    ("note turn desk light off", "notes", "add", {"text": "turn desk light off"}),
    ("note read my notes", "notes", "add", {"text": "read my notes"}),
    ("write down milk", "notes", "add", {"text": "milk"}),
    ("note:buy milk", "notes", "add", {"text": "buy milk"}),
    ("note - buy milk", "notes", "add", {"text": "- buy milk"}),
    ("note, .env and -5 (ok)!", "notes", "add", {"text": ".env and -5 (ok)!"}),
    ("turn desk-light, off", "demo", "switch_off", {"name": "desk-light"}),
    ("read,my last-note", "notes", "read_latest", {}),
    ("read my last note now", "notes", "read_latest", {}),  # close enough, and only tells (D-075)
    ("what time is", "clock", "time", {}),
]
UNSURE = [
    ("reed last nots please now", "read my last note"),
    ("turn desk light of", "turn {name} off"),
    ("launch", "launch rocket"),
    ("note", "note {text}"),
    ("nite buy milk", "note {text}"),
    ("not sure about that", "note {text}"),  # the only fixed word of a phrase with placeholders must be exact
    ("turn desk light off please", "turn {name} off"),  # words nothing takes
    ("turn desk light on now", "turn {name} on"),
    ("pln dentist on monday at 9 am", "plan {event} on {day} at {time}"),  # exact words before an event (D-053)
]
NONSENSE = ["zzzz qqqq", "what do you think about rain", "hello there", "", "!!!", "ok"]


@pytest.mark.parametrize(("text", "skill", "action", "args"), RIGHT)
def test_right_inputs_run(matcher: Matcher, text: str, skill: str, action: str, args: dict[str, Any]) -> None:
    assert outcome(matcher, text) == (skill, action, args)


@pytest.mark.parametrize(("text", "suggested"), UNSURE)
def test_unsure_inputs_only_suggest(matcher: Matcher, text: str, suggested: str) -> None:
    assert outcome(matcher, text) == suggested


@pytest.mark.parametrize("text", NONSENSE)
def test_nonsense_is_not_understood(matcher: Matcher, text: str) -> None:
    assert outcome(matcher, text) is None


@pytest.mark.parametrize(
    ("said", "event", "day", "at"),
    [
        ("plan dentist on friday at 5 pm", "dentist", date(2027, 1, 1), time(17)),
        ("plan dentist on friday at 9 am", "dentist", date(2027, 1, 8), time(9)),
        ("plan dentist today at 5 pm", "dentist", date(2027, 1, 1), time(17)),
        ("plan dentist tomorrow at 5 pm", "dentist", date(2027, 1, 2), time(17)),
        ("plan dentist on tomorrow at noon", "dentist", date(2027, 1, 2), time(12)),
        ("plan x on 5 March at midnight", "x", date(2027, 3, 5), time(0)),
        ("plan x on March 5 at 17:00", "x", date(2027, 3, 5), time(17)),
        ("plan x on Friday, at 5:30 pm?", "x", date(2027, 1, 1), time(17, 30)),
        ("plan x on monday at five thirty p.m.", "x", date(2027, 1, 4), time(17, 30)),
        (
            "plan Lunch on the Lawn, with Sam! on friday at 1 pm",
            "Lunch on the Lawn, with Sam!",
            date(2027, 1, 1),
            time(13),
        ),
        ("plan meet at HQ on monday at 9 am", "meet at HQ", date(2027, 1, 4), time(9)),
        ("plan look on friday at 2 pm on monday at 9 am", "look on friday at 2 pm", date(2027, 1, 4), time(9)),
        ("plan call today at 5 pm on monday at 9 am", "call today at 5 pm", date(2027, 1, 4), time(9)),
        ("plan see x on monday at 9 am tomorrow at 5 pm", "see x on monday at 9 am", date(2027, 1, 2), time(17)),
    ],
)
def test_day_and_time(matcher: Matcher, said: str, event: str, day: date, at: time) -> None:
    result = matcher.match(said, NOW)
    assert isinstance(result, Match), result
    assert result.args == {"event": event, "day": day, "time": at}


@pytest.mark.parametrize(
    ("said", "word"),
    [
        ("plan x on someday at 5 pm", "day"),
        ("plan x on 30 February at 5 pm", "date"),
        ("plan x on friday at 25:00", "time"),
        ("plan x on friday at 5", "am or pm"),
        ("plan x on friday at five", "am or pm"),
        ("plan x today at 9 am", "passed"),
        ("plan x today at 10:00 am", "passed"),
    ],
)
def test_unclear_or_past_day_and_time(matcher: Matcher, said: str, word: str) -> None:
    result = matcher.match(said, NOW)
    assert isinstance(result, BadArgs), result
    assert word in result.message


@pytest.mark.parametrize("text", ["5 pm", "5 PM", "5 p.m.", "five pm", "5 pm?", "5 pm.", "5pm", "17:00"])
def test_forms_of_five_pm(text: str) -> None:
    assert parse_time(text) == time(17)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12 am", time(0)),
        ("12 pm", time(12)),
        ("five fifteen am", time(5, 15)),
        ("five oh five pm", time(17, 5)),
        ("eleven forty five pm", time(23, 45)),
        ("09:05", time(9, 5)),
        ("0:30", time(0, 30)),
        ("noon.", time(12)),
    ],
)
def test_times(text: str, expected: time) -> None:
    assert parse_time(text) == expected


@pytest.mark.parametrize("text", ["13 pm", "0 am", "24:00", "5:60 pm", "17:00 pm", "soon", "", "five five pm", "pm"])
def test_bad_times(text: str) -> None:
    with pytest.raises(DayTimeError):
        parse_time(text)


def test_dates_come_round_next() -> None:
    today = date(2027, 3, 6)
    assert parse_day("5 March", today, None, NOW) == date(2028, 3, 5)
    assert parse_day("29 February", today, None, NOW) == date(2028, 2, 29)
    assert parse_day("6 march", today, None, NOW) == today
    now = datetime(2027, 3, 5, 10, 0, tzinfo=ZONE)
    assert parse_day("5 March", now.date(), time(11), now) == date(2027, 3, 5)
    assert parse_day("5 March", now.date(), time(10), now) == date(2028, 3, 5)
    leap = datetime(2028, 2, 29, 10, 0, tzinfo=ZONE)
    assert parse_day("29 February", leap.date(), time(9), leap) == date(2032, 2, 29)


@pytest.mark.parametrize("text", ["someday", "next friday", "5 Smarch", "31 April", "0 March", ""])
def test_bad_days(text: str) -> None:
    with pytest.raises(DayTimeError):
        parse_day(text, NOW.date(), None, NOW)


@pytest.mark.parametrize(
    ("phrase", "params", "text", "name", "value"),
    [
        ("note {text}", ["text"], "note one", "text", "one"),
        ("note {text}", ["text"], "note Two  Words", "text", "Two  Words"),
        ("note {text}", ["text"], "note 3, four.", "text", "3, four."),
        ("turn {name} on", ["name"], "turn lamp on", "name", "lamp"),
        ("turn {name} on", ["name"], "turn the Desk Light on!", "name", "the Desk Light"),
        ("turn {name} on", ["name"], "Turn fan on", "name", "fan"),
    ],
)
def test_placeholders(matcher: Matcher, phrase: str, params: list[str], text: str, name: str, value: str) -> None:
    result = matcher.match(text, NOW)
    assert isinstance(result, Match)
    assert (result.phrase, result.args) == (phrase, {name: value})
    assert matcher.validate(phrase, params) is None


@pytest.mark.parametrize(
    ("phrase", "params", "reason"),
    [
        ("  ", [], "empty"),
        ("a" * 201, [], "over 200"),
        ("{text}", ["text"], "fixed word"),
        ("!! {text}", ["text"], "fixed word"),
        ("say {word}", ["text"], "Unknown placeholder"),
        ("say {text", ["text"], "bracket"),
        ("say {text}}", ["text"], "bracket"),
        ("say it", ["text"], "exactly: {text}"),
        ("say {text} and {text}", ["text"], "exactly"),
        ("say {text}", [], "no placeholders"),
        ("add {event} {day}", ["event", "day"], "between"),
    ],
)
def test_refused_phrases(phrase: str, params: list[str], reason: str) -> None:
    assert reason in (validate(phrase, params, 200) or "")


def test_phrase_key_is_normalised() -> None:
    assert parse("What is  the DATE?").key == parse("what\u2019s the date").key == "what's the date"
    assert parse("Note, {text}!").key == "note {text}"


def test_similar(matcher: Matcher) -> None:
    assert matcher.similar("read my last notes") == "read my last note"
    assert matcher.similar("Read my last note") == "read my last note"
    assert matcher.similar("feed the cat") is None


def test_two_close_actions_run_nothing(client: TestClient, matcher: Matcher) -> None:
    add = "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES (?, ?, 'demo', ?) RETURNING id"
    db = client.app.state.db  # type: ignore[attr-defined]
    assert client.portal is not None

    async def with_two_phrases() -> None:
        await db.execute(add, ("open the gate", "open the gate", "launch"))
        await db.execute(add, ("open the game", "open the game", "peek"))
        await matcher.reload()

    async def without_them() -> None:
        await db.execute("DELETE FROM commands WHERE phrase LIKE 'open the %'")
        await matcher.reload()

    client.portal.call(with_two_phrases)
    try:
        # One letter from both: 92 each, so there is no lead.
        assert isinstance(matcher.match("open the gaze", NOW), Suggestion)
        assert isinstance(matcher.match("open the gate", NOW), Match)
    finally:
        client.portal.call(without_them)
    assert matcher.match("open the gate", NOW) is None


def test_reload_leaves_out_disabled_deleted_and_broken_rows(client: TestClient, matcher: Matcher) -> None:
    db = client.app.state.db  # type: ignore[attr-defined]
    assert client.portal is not None

    async def add_rows() -> None:
        for phrase, skill, action, enabled, deleted in [
            ("alpha one", "gone", "launch", 1, 0),
            ("beta two", "demo", "gone", 1, 0),
            ("gamma three {text}", "demo", "launch", 1, 0),
            ("delta four", "demo", "launch", 0, 0),
            ("epsilon five", "demo", "launch", 1, 1),
        ]:
            await db.execute(
                "INSERT INTO commands (phrase, phrase_key, skill, action, enabled, deleted) VALUES (?, ?, ?, ?, ?, ?)",
                (phrase, phrase, skill, action, enabled, deleted),
            )
        await matcher.reload()

    client.portal.call(add_rows)
    for said in ("alpha one", "beta two", "gamma three x", "delta four", "epsilon five"):
        assert not isinstance(matcher.match(said, NOW), Match | BadArgs), said


def test_phrase_key_keeps_its_placeholders() -> None:
    assert parse("note {text}").key != parse("note text").key


def test_an_exact_phrase_needs_no_margin_and_a_tie_runs_nothing(client: TestClient, matcher: Matcher) -> None:
    db = client.app.state.db  # type: ignore[attr-defined]
    assert client.portal is not None
    add = "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES (?, ?, 'demo', ?)"

    async def rows() -> None:
        await db.execute(add, ("water the garden beds", "water the garden beds", "launch"))
        await db.execute(add, ("water the garden bed", "water the garden bed", "peek"))
        await db.execute(add, ("{name} go now", "{name} go now", "switch_on"))
        await db.execute(add, ("go now {name}", "go now {name}", "switch_off"))
        await matcher.reload()

    async def remove() -> None:
        await db.execute("DELETE FROM commands WHERE phrase LIKE 'water %' OR phrase LIKE '%go now%'")
        await matcher.reload()

    client.portal.call(rows)
    try:
        exact = matcher.match("water the garden bed", NOW)  # the other scores 98
        assert isinstance(exact, Match) and exact.action == "peek"
        assert isinstance(matcher.match("go now go now", NOW), Suggestion)
    finally:
        client.portal.call(remove)


def test_private_first_words(matcher: Matcher) -> None:
    assert matcher.private_first_words == {"plan", "peek", "whisper"}


def test_similar_can_leave_out_the_phrase_being_edited(matcher: Matcher) -> None:
    assert matcher.similar("read my last note", ignore="read my last note") != "read my last note"
