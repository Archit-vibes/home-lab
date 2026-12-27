"""Which question a yes or no answers: the order inputs were given in (D-068, BL-47) and what the page was showing
(D-069, TF-12). A clip is slowed down here by holding its voice check."""

import asyncio
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from typing import Any

import pytest

from core.pipeline import CANCELLED, NOT_ASKED_YET, NOT_SHOWN, NOTHING_TO_CONFIRM, REJECTED, Pipeline
from tests.fakes.app import session_of
from tests.fakes.demo_skill import calls
from tests.fakes.speech import recording

from .conftest import App
from .socket import answer, connect, end, speak, start, typed

ASK = "launch rocket"
PLAN = "plan dentist on friday at 5 pm"


@contextmanager
def slow_check(app: App) -> Iterator[threading.Event]:
    """Every clip's voice check waits until the event is set."""
    release = threading.Event()

    async def wait() -> None:
        assert await asyncio.to_thread(release.wait, 10), "never released"

    app.check.before.append(wait)
    try:
        yield release
    finally:
        release.set()


def give(app: App, socket: Any, id: str, said: str, **shown: str) -> None:
    """A whole clip, naming the question on the screen only if told to. Its answer is not waited for."""
    app.stt.texts = [said]
    socket.send_json({"type": "clip.start", "id": id, "mime": "audio/mp4", "source": "phone", **shown})
    end(socket, id, recording())


def text(socket: Any, id: str, said: str, **named: Any) -> dict[str, Any]:
    """A typed input that names exactly what it is told to."""
    socket.send_json({"type": "text", "id": id, "text": said, **named})
    return answer(socket, id)


def tap(socket: Any, id: str, question: dict[str, Any], choice: str = "yes") -> dict[str, Any]:
    socket.send_json({"type": "confirm", "id": id, "confirm_id": question["confirm"]["id"], "answer": choice})
    return answer(socket, id)


# BL-47


def test_a_slow_clip_does_not_replace_the_question_of_a_newer_typed_add(app: App) -> None:
    with connect(app.client) as socket, slow_check(app) as release:
        give(app, socket, "c1", "Jarvis, " + ASK)
        newer = typed(socket, "c2", PLAN)
        release.set()
        older = answer(socket, "c1")
        assert (older["status"], older["reply"], older["confirm"]) == ("cancelled", CANCELLED, None)
        yes = text(socket, "c3", "yes", confirm_id=newer["confirm"]["id"])  # an older reply changes nothing shown
        assert yes["reply"] == "Planned dentist."
    assert [call[0] for call in calls()] == ["plan"]


def test_a_slow_clip_that_asks_nothing_leaves_the_newer_question(app: App) -> None:
    with connect(app.client) as socket, slow_check(app) as release:
        give(app, socket, "c1", "Jarvis, what time is it")
        newer = typed(socket, "c2", ASK)
        release.set()
        assert answer(socket, "c1")["status"] == "ok"  # it still runs
        assert tap(socket, "c3", newer)["reply"] == "Launched."


@pytest.mark.parametrize("word", ["yes", "no"])
def test_an_older_spoken_answer_does_not_answer_a_newer_question(app: App, word: str) -> None:
    with connect(app.client) as socket:
        first = typed(socket, "c1", ASK)
        app.clock.advance(1)
        with slow_check(app) as release:
            give(app, socket, "c2", word, confirm_id=first["confirm"]["id"])
            newer = typed(socket, "c3", PLAN)
            release.set()
            older = answer(socket, "c2")
        assert (older["reply"], older["confirm"]) == (NOT_ASKED_YET, None)
        assert calls() == []
        assert tap(socket, "c4", newer)["reply"] == "Planned dentist."


def test_a_late_clip_of_a_dropped_socket_leaves_the_question_of_the_new_one(app: App) -> None:
    pipeline: Pipeline = app.client.app.state.pipeline  # type: ignore[attr-defined]
    with slow_check(app) as release:
        with connect(app.client) as old:
            give(app, old, "c1", "no")
            old.send_json({"type": "ping"})
            assert old.receive_json() == {"type": "pong"}
        with connect(app.client) as new:
            typed(new, "c2", ASK)
            release.set()
            assert app.client.portal
            app.client.portal.call(pipeline.close)
            assert typed(new, "c3", "yes")["reply"] == "Launched."


def test_a_clip_is_given_when_it_ends_not_when_it_starts(app: App) -> None:
    with connect(app.client) as socket:
        app.stt.texts = ["Jarvis, what time is it"]
        start(socket, "c1")
        asked = typed(socket, "c2", ASK)
        end(socket, "c1", recording())
        answer(socket, "c1")
        assert tap(socket, "c3", asked)["message"] == "That question has expired."
    assert calls() == []


def test_a_typed_command_overtaken_by_a_clip_asks_nothing(app: App) -> None:
    with connect(app.client) as socket:
        typed(socket, "c0", "what time is it")  # loads the test skill
        slow = sys.modules["jarvis_skills.demo.handler"]
        socket.send_json({"type": "text", "id": "c1", "text": "ponder slowly"})
        assert app.client.portal
        app.client.portal.call(slow.asking.wait)
        app.stt.texts = ["Jarvis, " + ASK]
        newer = speak(socket, "c2")
        app.client.portal.call(slow.answer_now.set)
        assert answer(socket, "c1")["status"] == "cancelled"
        assert tap(socket, "c3", newer)["reply"] == "Launched."


def test_a_rejected_clip_does_not_void_a_question_still_being_made(app: App) -> None:
    with connect(app.client) as socket:
        typed(socket, "c0", "what time is it")
        slow = sys.modules["jarvis_skills.demo.handler"]
        socket.send_json({"type": "text", "id": "c1", "text": "ponder slowly"})
        assert app.client.portal
        app.client.portal.call(slow.asking.wait)
        app.check.accept = False
        assert speak(socket, "c2")["status"] == "rejected"
        app.client.portal.call(slow.answer_now.set)
        assert answer(socket, "c1")["status"] == "confirm"


def test_a_refusal_given_before_a_question_leaves_it(app: App) -> None:
    pipeline = app.client.app.state.pipeline  # type: ignore[attr-defined]
    session = session_of(app.client)
    with connect(app.client) as socket:
        assert app.client.portal
        early = app.client.portal.call(pipeline.stamp, session)
        asked = typed(socket, "c1", ASK)
        app.client.portal.call(partial(pipeline.refuse, session, order=early))
        assert tap(socket, "c2", asked)["reply"] == "Launched."


# TF-12


@pytest.mark.parametrize("named", [{}, {"confirm_id": "another"}, {"confirm_id": None}, {"confirm_id": 7}])
def test_a_typed_yes_without_the_shown_question_runs_nothing(app: App, named: dict[str, Any]) -> None:
    with connect(app.client) as socket:
        asked = typed(socket, "c1", ASK)
        refused = text(socket, "c2", "yes", **named)
        assert (refused["status"], refused["reply"]) == ("unknown", NOT_SHOWN)
        # dropped, so that no later yes is mistaken for its answer
        assert text(socket, "c3", "yes", confirm_id=asked["confirm"]["id"])["reply"] == NOTHING_TO_CONFIRM
    assert calls() == []


def test_a_yes_sent_while_the_question_is_held_back_runs_nothing(app: App) -> None:
    """The page has not read the question yet, so it names none."""
    with connect(app.client) as socket:
        socket.send_json({"type": "text", "id": "c1", "text": ASK})
        socket.send_json({"type": "text", "id": "c2", "text": "yes"})
        assert answer(socket, "c2")["reply"] in (NOT_SHOWN, NOTHING_TO_CONFIRM)
    assert calls() == []


def test_a_no_needs_no_question_on_the_screen(app: App) -> None:
    with connect(app.client) as socket:
        asked = typed(socket, "c1", ASK)
        assert text(socket, "c2", "no")["reply"] == CANCELLED
        assert tap(socket, "c3", asked)["message"] == "That question has expired."


def test_a_spoken_yes_names_what_was_shown_when_recording_began(app: App) -> None:
    with connect(app.client) as socket:
        typed(socket, "c1", ASK)
        app.clock.advance(1)
        give(app, socket, "c2", "yes")
        assert answer(socket, "c2")["reply"] == NOT_SHOWN
        asked = typed(socket, "c3", ASK)
        app.clock.advance(1)
        give(app, socket, "c4", "yes", confirm_id=asked["confirm"]["id"])
        assert answer(socket, "c4")["reply"] == "Launched."
    assert calls() == [("launch",)]


def test_a_spoken_yes_from_before_the_question_says_it_again(app: App) -> None:
    """The buttons come back with this reply, and the question may never have arrived."""
    with connect(app.client) as socket:
        app.stt.texts = ["yes"]
        start(socket, "c1")
        app.clock.advance(1)
        asked = typed(socket, "c2", ASK)
        end(socket, "c1", recording())
        result = answer(socket, "c1")
    assert result["reply"] == f"{NOT_ASKED_YET} {asked['reply']}"
    assert result["confirm"] == asked["confirm"]
    assert calls() == []


def test_a_short_clip_of_a_page_not_showing_the_question_gets_no_buttons(app: App) -> None:
    app.check.accept = False
    with connect(app.client) as socket:
        asked = typed(socket, "c1", ASK)
        app.clock.advance(1)
        app.stt.texts = ["yes"]
        socket.send_json({"type": "clip.start", "id": "c2", "mime": "audio/mp4", "source": "phone"})
        end(socket, "c2", recording(speech=0.5))
        result = answer(socket, "c2")
        assert (result["reply"], result["confirm"]) == (REJECTED, None)
        assert tap(socket, "c3", asked)["reply"] == "Launched."  # a rejected clip leaves the question
