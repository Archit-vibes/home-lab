"""R-018, R-039, R-185 and R-186: edges of the matcher with the shipped calendar phrases."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.matcher import BadArgs, Match, Matcher, Suggestion
from tests.fakes.app import local_client, settings_for

NOW = datetime(2027, 1, 1, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))  # a Friday


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    tmp_path: Path = tmp_path_factory.mktemp("q2matching")
    with local_client(create_app(settings_for(tmp_path))) as running:
        yield running


@pytest.fixture
def matcher(client: TestClient) -> Matcher:
    found: Matcher = client.app.state.matcher  # type: ignore[attr-defined]
    return found


@pytest.mark.parametrize(
    ("said", "title", "day", "at"),
    [
        ("add Lunch on the Lawn, with Sam! on friday at 1 pm", "Lunch on the Lawn, with Sam!", date(2027, 1, 1), 13),
        ("add meet at HQ on monday at 9 am", "meet at HQ", date(2027, 1, 4), 9),
        ("add turn the heating on on monday at 9 am", "turn the heating on", date(2027, 1, 4), 9),
        ("add party on monday at 5 pm on tuesday at 6 pm", "party on monday at 5 pm", date(2027, 1, 5), 18),
        ("add dinner at 8 on monday at 9 pm", "dinner at 8", date(2027, 1, 4), 21),
        ("add report on sales today at 5 pm", "report on sales", date(2027, 1, 1), 17),
        ("add lunch today on monday at 5 pm", "lunch today", date(2027, 1, 4), 17),
        ("add today and tomorrow tomorrow at noon", "today and tomorrow", date(2027, 1, 2), 12),
        ("add -5 degrees check on monday at 9 am", "-5 degrees check", date(2027, 1, 4), 9),
    ],
)
def test_the_title_is_cut_at_the_last_valid_day_and_time(
    matcher: Matcher, said: str, title: str, day: date, at: int
) -> None:
    result = matcher.match(said, NOW)
    assert isinstance(result, Match), result
    assert (result.skill, result.action) == ("calendar", "add")
    assert result.args == {"event": title, "day": day, "time": time(at)}


@pytest.mark.parametrize(
    "tail",
    [
        "on friday at 5 p.m",  # the voice path removes the last full stop
        "on Friday at 5PM.",
        "on Friday, at 5 pm",
        "on friday at five p.m.",
        "on friday at 5:00 p.m.",
        "on friday at 5 p. m.",
        "on FRIDAY AT 5 PM?",
    ],
)
def test_more_forms_speech_to_text_writes(matcher: Matcher, tail: str) -> None:
    result = matcher.match(f"add tea {tail}", NOW)
    assert isinstance(result, Match), result
    assert result.args == {"event": "tea", "day": date(2027, 1, 1), "time": time(17)}


@pytest.mark.parametrize(
    "said",
    [
        "add x today at 10 am",  # exactly now is not ahead
        "add x today at midnight",
        "add x today at 9:59 am",
        "add x on monday at 0 pm",
        "add x on monday at 13 pm",
        "add x on monday at 24:00",
        "add x on 31 april at 5 pm",
        "add x on 0 march at 5 pm",
        "add x on next monday at 5 pm",
        "add x on monday at five",
    ],
)
def test_an_unclear_or_past_time_is_refused_with_a_message(matcher: Matcher, said: str) -> None:
    result = matcher.match(said, NOW)
    assert isinstance(result, BadArgs), result
    assert result.message


@pytest.mark.parametrize("said", ["add on monday at 9 am", "add tomorrow at 9 am"])
def test_an_event_with_no_title_is_never_added(matcher: Matcher, said: str) -> None:
    assert not isinstance(matcher.match(said, NOW), Match)


def test_a_wrong_short_word_is_only_suggested(matcher: Matcher) -> None:
    assert isinstance(matcher.match("ad tea on friday at 5 pm", NOW), Suggestion)
