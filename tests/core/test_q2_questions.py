"""D-064 and R-199 on the pipeline itself: which connection, which question, which yes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.pipeline import (
    CANCELLED,
    NOT_ASKED_YET,
    NOT_HERE,
    NOTHING_TO_CONFIRM,
    TOO_SHORT,
    CommandResult,
    ConfirmationNotFound,
    Link,
    Pipeline,
)
from tests.fakes.app import FakeClock, history, running, session_of
from tests.fakes.demo_skill import calls, with_demo


class Asker:
    def __init__(self, client: TestClient, clock: FakeClock) -> None:
        self.client = client
        self.clock = clock
        self.shown: dict[Link | None, str | None] = {}  # the question each page has on its screen
        self.session = session_of(client)
        self.pipeline: Pipeline = client.app.state.pipeline  # type: ignore[attr-defined]
        self.least: float = client.app.state.settings.config.voice_check.confirm_min_seconds  # type: ignore[attr-defined]

    def _call(self, work: Any) -> Any:
        assert self.client.portal is not None
        return self.client.portal.call(work)

    def say(self, text: str, link: Link | None, **voice: Any) -> CommandResult:
        voice.setdefault("source", "typed")
        voice.setdefault("shown", self.shown.get(link))
        run = partial(self.pipeline.run_text, text, session=self.session, link=link, **voice)
        result: CommandResult = self._call(run)
        self.shown[link] = result.confirm.id if result.confirm else None
        return result

    def spoken(self, text: str, link: Link, seconds: float) -> CommandResult:
        """Recorded one second from now, so after any question already asked."""
        self.clock.advance(1)
        return self.say(text, link, source="voice", speech_seconds=seconds, recorded_at=self.clock.utcnow())

    def drop(self, link: Link) -> None:
        self._call(partial(self.pipeline.disconnected, link))

    def tap(self, result: CommandResult) -> CommandResult:
        assert result.confirm is not None
        found: CommandResult = self._call(partial(self.pipeline.answer, result.confirm.id, True, session=self.session))
        return found

    def short(self, seconds: float, link: Link | None) -> CommandResult | None:
        run = partial(
            self.pipeline.short_reply, seconds, session=self.session, link=link, shown=self.shown.get(link)
        )
        found: CommandResult | None = self._call(run)
        return found


@pytest.fixture
def asker(tmp_path: Path) -> Iterator[Asker]:
    clock = FakeClock()
    with running(tmp_path, clock, skills_dir=with_demo(tmp_path)) as client:
        yield Asker(client, clock)


def test_losing_another_connection_keeps_the_question(asker: Asker) -> None:
    mine, other = Link(), Link()
    asker.say("launch rocket", mine)
    asker.drop(other)
    assert asker.say("yes", mine).reply == "Launched."
    assert calls() == [("launch",)]


def test_an_older_connection_dropping_keeps_the_newer_question(asker: Asker) -> None:
    old, new = Link(), Link()
    first = asker.say("launch rocket", old)
    second = asker.say("launch rocket", new)
    asker.drop(old)
    with pytest.raises(ConfirmationNotFound):
        asker.tap(first)
    assert asker.tap(second).reply == "Launched."
    assert calls() == [("launch",)]


def test_a_question_asked_over_http_outlives_a_dropped_socket(asker: Asker) -> None:
    asked = asker.say("launch rocket", None)
    asker.drop(Link())
    assert asker.tap(asked).reply == "Launched."


def test_nothing_is_asked_on_a_connection_already_gone(asker: Asker) -> None:
    link = Link()
    asker.drop(link)
    result = asker.say("launch rocket", link)
    assert (result.status, result.reply, result.confirm) == ("cancelled", CANCELLED, None)
    assert asker.say("yes", Link()).reply == NOTHING_TO_CONFIRM
    assert calls() == []


def test_a_no_from_elsewhere_voids_the_question_too(asker: Asker) -> None:
    mine = Link()
    asked = asker.say("launch rocket", mine)
    assert asker.say("no", Link()).reply == NOT_HERE
    assert asker.say("yes", mine).reply == NOTHING_TO_CONFIRM
    with pytest.raises(ConfirmationNotFound):
        asker.tap(asked)
    assert calls() == []


def test_any_other_input_from_another_connection_cancels_the_question(asker: Asker) -> None:
    mine = Link()
    asker.say("launch rocket", mine)
    asker.say("what time is it", Link())
    assert asker.say("yes", mine).reply == NOTHING_TO_CONFIRM
    assert calls() == []


def test_a_question_expires_at_its_time_not_after(asker: Asker) -> None:
    mine = Link()
    asked = asker.say("launch rocket", mine)
    assert asked.confirm is not None
    asker.clock.moment = asked.confirm.expires_at
    assert asker.say("yes", mine).reply == NOTHING_TO_CONFIRM
    assert calls() == []


def test_a_yes_after_the_events_time_saves_nothing(asker: Asker) -> None:
    """D-015: the time was ahead when asked and is not when answered."""
    mine = Link()
    asker.clock.advance(7 * 3600 - 30)  # 16:59:30 local
    asked = asker.say("plan tea on friday at 5 pm", mine)
    assert asked.status == "confirm", asked.reply
    asker.clock.advance(31)
    assert asker.say("yes", mine).status == "error"
    assert calls() == []


# R-199


@pytest.mark.parametrize("under", [0.001, 0.5, None])
def test_a_spoken_yes_under_the_minimum_keeps_the_question_for_one_tap(asker: Asker, under: float | None) -> None:
    mine = Link()
    asked = asker.say("launch rocket", mine)
    seconds = 0.0 if under is None else asker.least - under
    reply = asker.spoken("yes", mine, seconds)
    assert (reply.status, reply.reply, reply.confirm) == ("confirm", TOO_SHORT, asked.confirm)
    assert calls() == []
    assert asker.tap(asked).reply == "Launched."
    assert calls() == [("launch",)]
    with pytest.raises(ConfirmationNotFound):
        asker.tap(asked)


def test_a_spoken_yes_of_exactly_the_minimum_counts(asker: Asker) -> None:
    mine = Link()
    asker.say("launch rocket", mine)
    assert asker.spoken("yes", mine, asker.least).reply == "Launched."


def test_a_spoken_yes_recorded_at_the_moment_of_asking_does_not_count(asker: Asker) -> None:
    mine = Link()
    asker.say("launch rocket", mine)
    result = asker.say("yes", mine, source="voice", speech_seconds=2.0, recorded_at=asker.clock.utcnow())
    assert result.reply == NOT_ASKED_YET
    assert calls() == []


def test_a_short_clip_is_answered_only_for_a_question_waiting_on_that_connection(asker: Asker) -> None:
    mine = Link()
    assert asker.short(0.2, mine) is None
    asked = asker.say("launch rocket", mine)
    assert asker.short(0.2, Link()) is None
    assert asker.short(0.2, None) is None
    assert asker.short(asker.least, mine) is None
    reply = asker.short(asker.least - 0.001, mine)
    assert reply is not None
    assert (reply.reply, reply.confirm, reply.heard, reply.touches) == (TOO_SHORT, asked.confirm, None, False)
    assert history(asker.client)[0]["heard_text"] is None
    asker.clock.moment += timedelta(hours=1)
    assert asker.short(0.2, mine) is None
