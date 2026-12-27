"""Mishearings of "add", accepted for spoken input and only where a yes is asked first (AC-18, D-067)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from core.matcher import BadArgs, Match, Matcher, Suggestion
from tests.fakes.app import running

NOW = datetime(2027, 1, 1, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))  # a Friday


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    with running(tmp_path_factory.mktemp("misheard")) as app_client:
        yield app_client


@pytest.fixture
def matcher(client: TestClient) -> Matcher:
    return client.app.state.matcher  # type: ignore[attr-defined,no-any-return]


@pytest.mark.parametrize("first", ["Ad", "at", "Ed"])
@pytest.mark.parametrize(
    ("rest", "event", "day", "at"),
    [
        ("team lunch on Monday at 1 p.m.", "team lunch", date(2027, 1, 4), time(13)),
        ("Car Service tomorrow at 9am.", "Car Service", date(2027, 1, 2), time(9)),
    ],
)
def test_a_spoken_mishearing_of_add_asks(
    matcher: Matcher, first: str, rest: str, event: str, day: date, at: time
) -> None:
    found = matcher.match(f"{first} {rest}", NOW, spoken=True)
    assert isinstance(found, Match), found
    assert (found.skill, found.action) == ("calendar", "add")
    assert found.args == {"event": event, "day": day, "time": at}


@pytest.mark.parametrize("first", ["Ad", "at", "Ed"])
def test_typed_words_are_taken_as_written(matcher: Matcher, first: str) -> None:
    assert not isinstance(matcher.match(f"{first} team lunch on Monday at 1 pm", NOW), Match | BadArgs)


@pytest.mark.parametrize(
    "text",
    [
        "At the station on Friday at five the train was late.",
        "at the office on Monday at 5 pm",
        "At what time on Monday at 5?",
        "at my desk today at 5 pm",
        "Ed is coming on Monday at 5 pm",
        "Had lunch with Sam on Monday at 1 pm",
        "A dinner with Priya on Saturday at 8 pm",
        "And then we met on Monday at 5 pm",
        "I had a long day at the office.",
        "At five we were still waiting.",
        "at home",
        "add it all up and see",
        "Ad break",
    ],
)
def test_ordinary_sentences_ask_nothing(matcher: Matcher, text: str) -> None:
    assert not isinstance(matcher.match(text, NOW, spoken=True), Match | BadArgs)


@pytest.mark.parametrize(
    "text", ["no the plumber comes at noon", "not the plumber comes at noon", "Notebook train tickets", "at buy milk"]
)
def test_nothing_that_saves_without_asking_takes_a_mishearing(matcher: Matcher, text: str) -> None:
    found = matcher.match(text, NOW, spoken=True)
    assert found is None or isinstance(found, Suggestion), found


def test_a_past_time_is_explained(matcher: Matcher) -> None:
    found = matcher.match("at team lunch today at 9 am", NOW, spoken=True)
    assert isinstance(found, BadArgs) and found.action == "add"


async def test_only_an_action_that_asks_takes_a_mishearing(client: TestClient, matcher: Matcher) -> None:
    """The same first word on an action that acts at once stays exact."""
    assert client.portal is not None
    db = client.app.state.db  # type: ignore[attr-defined]
    client.portal.call(
        db.execute,
        "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES (?, ?, 'notes', 'add')",
        ("add to notes {text}", "add to notes {text}"),
    )
    client.portal.call(matcher.reload)
    assert isinstance(matcher.match("add to notes milk", NOW, spoken=True), Match)
    assert not isinstance(matcher.match("at to notes milk", NOW, spoken=True), Match)
