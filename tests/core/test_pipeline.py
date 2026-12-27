"""Wake names, confirmations and history (contracts section 6)."""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import replace
from datetime import date, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core import auth
from core.app import create_app
from core.pipeline import CommandResult, ConfirmationNotFound
from tests.fakes.app import FakeClock, history, local_client, query, say, session_of, settings_for
from tests.fakes.demo_skill import calls, module, with_demo
from tests.fakes.page import PAGE, on_screen, say_on_page

PLAN = "plan dentist on monday at 5 pm"
PLANNED = ("plan", "dentist", date(2027, 1, 4), time(17))


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(tmp_path: Path, clock: FakeClock) -> Iterator[TestClient]:
    app = create_app(settings_for(tmp_path, skills_dir=with_demo(tmp_path)), clock=clock)
    with local_client(app) as running:
        yield running


def tap(client: TestClient, confirm_id: str, answer: str) -> Any:
    return client.post("/api/confirm", json={"id": confirm_id, "answer": answer})


def voice(
    client: TestClient, text: str, speech_seconds: float | None = 3, session: str = "", after: float = 1
) -> CommandResult:
    """A clip whose recording began `after` seconds from now."""
    assert client.portal is not None
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]
    recorded_at = client.app.state.clock.utcnow() + timedelta(seconds=after)  # type: ignore[attr-defined]

    async def run() -> CommandResult:
        result: CommandResult = await pipeline.run_text(
            text,
            source="voice",
            session=auth.Session(session, None) if session else session_of(client),
            link=PAGE,
            shown=on_screen(client),
            speech_seconds=speech_seconds,
            recorded_at=recorded_at,
        )
        return result

    return client.portal.call(run)


def test_a_question_runs_nothing_until_yes_and_then_once(client: TestClient) -> None:
    asked = say_on_page(client, PLAN)
    assert asked["status"] == "confirm"
    assert asked["reply"] == "Plan dentist on 2027-01-04 at 17:00:00?"
    assert asked["confirm"]["expires_at"] == "2027-01-01T04:31:00Z"
    assert calls() == []
    assert say_on_page(client, "Yes.")["reply"] == "Planned dentist."
    assert say_on_page(client, "yes")["reply"] == "There is nothing to confirm."
    assert tap(client, asked["confirm"]["id"], "yes").status_code == 404
    assert calls() == [PLANNED]


def test_tapping_yes_runs_once(client: TestClient) -> None:
    confirm_id = say(client, "launch rocket")["confirm"]["id"]
    assert tap(client, confirm_id, "yes").json()["reply"] == "Launched."
    assert tap(client, confirm_id, "yes").status_code == 404
    assert calls() == [("launch",)]


def test_no_runs_nothing(client: TestClient) -> None:
    for answer in ("tap", "typed"):
        confirm_id = say_on_page(client, "launch rocket")["confirm"]["id"]
        result = tap(client, confirm_id, "no").json() if answer == "tap" else say_on_page(client, "Jarvis, no")
        assert (result["status"], result["reply"]) == ("cancelled", "Cancelled. Nothing was done.")
        assert say_on_page(client, "yes")["reply"] == "There is nothing to confirm."
    assert calls() == []
    assert say_on_page(client, "no")["reply"] == "There is nothing to confirm."


@pytest.mark.parametrize("other", ["maybe", "note x", "Jarvis", "Yuki, what time is it", "Yuki, note x", "zzzz qqqq"])
def test_any_other_input_cancels(client: TestClient, other: str) -> None:
    say(client, "launch rocket")
    say(client, other)
    assert say(client, "yes")["reply"] == "There is nothing to confirm."
    assert calls() == []


def test_the_question_expires(client: TestClient, clock: FakeClock) -> None:
    confirm_id = say(client, "launch rocket")["confirm"]["id"]
    clock.advance(60)
    assert tap(client, confirm_id, "yes").status_code == 404
    assert say(client, "yes")["reply"] == "There is nothing to confirm."
    assert calls() == []


def test_another_session_cannot_answer(client: TestClient) -> None:
    confirm_id = say(client, "launch rocket")["confirm"]["id"]
    assert voice(client, "yes", session="someone-else").reply == "There is nothing to confirm."
    assert client.portal is not None
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def answer() -> None:
        await pipeline.answer(confirm_id, True, session=auth.Session("someone-else", None))

    with pytest.raises(ConfirmationNotFound):
        client.portal.call(answer)
    assert calls() == []


def test_a_spoken_yes_too_short_to_check_keeps_the_question(client: TestClient) -> None:
    asked = say_on_page(client, "launch rocket")["confirm"]["id"]
    short = voice(client, "Yes.", speech_seconds=0.4)
    assert short.status == "confirm"
    assert short.confirm is not None and short.confirm.id == asked
    assert "Tap" in short.reply
    assert calls() == []
    assert tap(client, asked, "yes").json()["reply"] == "Launched."
    assert calls() == [("launch",)]


@pytest.mark.parametrize("spoken", ["yes", "Jarvis, yes."])
def test_a_spoken_yes_with_or_without_a_name(client: TestClient, spoken: str) -> None:
    say_on_page(client, "launch rocket")
    assert voice(client, spoken).status == "ok"
    assert calls() == [("launch",)]


def test_a_handler_can_refuse_before_asking(client: TestClient) -> None:
    result = say(client, "plan refuse this on monday at 5 pm")
    assert (result["status"], result["reply"], result["confirm"]) == ("error", "I will not plan refuse this.", None)
    assert say(client, "yes")["reply"] == "There is nothing to confirm."


@pytest.mark.parametrize("said", ["Yuki, note x", "YUKI: note x", "yuki - note x", "Yuki note x", "  Yuki!  note x"])
def test_a_name_switches_and_stays(client: TestClient, said: str) -> None:
    assert say(client, said)["personality"] == "yuki"
    assert say(client, "note y")["personality"] == "yuki"
    assert [row["text"] for row in query(client, "SELECT text FROM notes")] == ["x", "y"]


def test_a_name_later_in_the_sentence_changes_nothing(client: TestClient) -> None:
    assert say(client, "note call Yuki")["personality"] == "jarvis"
    assert query(client, "SELECT text FROM notes") == [{"text": "call Yuki"}]


def test_a_name_alone_greets(client: TestClient) -> None:
    result = say(client, "Yuki")
    assert result["personality"] == "yuki"
    assert result["reply"] in ("Hi, I'm here.", "You called? Here I am.")


def test_a_name_with_an_unclear_command_still_switches(client: TestClient) -> None:
    result = say(client, "Yuki, zzzz")
    assert (result["status"], result["personality"]) == ("unknown", "yuki")
    assert say(client, "note x")["personality"] == "yuki"


@pytest.mark.parametrize("said", ["what time is it", "hey Jarvis what time is it", "travis what time is it"])
def test_speech_without_a_name_runs_nothing(client: TestClient, said: str) -> None:
    result = voice(client, said)
    assert result.status == "unknown"
    assert "say a name" in result.reply


def test_speech_loses_one_final_full_stop(client: TestClient) -> None:
    voice(client, " Jarvis, note call Yuki. ")
    voice(client, "Jarvis, note wait..")
    assert [row["text"] for row in query(client, "SELECT text FROM notes")] == ["call Yuki", "wait."]


def test_suggestion_and_unknown_run_nothing(client: TestClient) -> None:
    suggested = say(client, "reed last nots please now")
    assert (suggested["status"], suggested["suggestion"]) == ("suggestion", "read my last note")
    assert "read my last note" in suggested["reply"]
    assert say(client, "zzzz qqqq")["status"] == "unknown"


def test_history(client: TestClient) -> None:
    say_on_page(client, "note a  b!")
    say_on_page(client, "zzzz")
    say_on_page(client, PLAN)
    say_on_page(client, "no")
    client.portal.call(client.app.state.pipeline.record_rejected, session_of(client))  # type: ignore[union-attr,attr-defined]
    rows = [(r["heard_text"], r["action"], r["result"], r["status"], r["source"]) for r in history(client)]
    assert rows[::-1] == [
        ("note a  b!", "notes.add", "Noted.", "ok", "typed"),
        ("zzzz", None, "Sorry, I didn't understand that.", "unknown", "typed"),
        ("plan {event} on {day} at {time}", "demo.plan", "(private)", "confirm", "typed"),
        ("plan {event} on {day} at {time}", "demo.plan", "(private)", "cancelled", "typed"),
        (None, None, "rejected", "rejected", "voice"),
    ]


def test_a_private_action_keeps_its_summary_and_never_caches_audio(client: TestClient) -> None:
    say_on_page(client, PLAN)
    assert client.portal is not None
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def yes() -> CommandResult:
        result: CommandResult = await pipeline.run_text(
            "yes", source="typed", session=session_of(client), link=PAGE, shown=on_screen(client)
        )
        return result

    result = client.portal.call(yes)
    assert result.fixed is False  # the handler said fixed=True
    assert history(client)[0]["result"] == "planned"
    assert history(client)[0]["heard_text"] == "plan {event} on {day} at {time}"


def test_a_command_survives_its_caller_going_away(client: TestClient) -> None:
    """A dropped connection neither cancels nor repeats a command."""
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def cancel_the_caller() -> None:
        caller = asyncio.create_task(pipeline.run_text("note kept", source="typed", session=session_of(client)))
        await asyncio.sleep(0)
        caller.cancel()
        await pipeline.close()

    assert client.portal is not None
    client.portal.call(cancel_the_caller)
    assert query(client, "SELECT text FROM notes") == [{"text": "kept"}]


def run(client: TestClient, work: Callable[[Any], Awaitable[Any]]) -> Any:
    """Await `work(pipeline)` on the app's loop."""
    assert client.portal is not None
    return client.portal.call(work, client.app.state.pipeline)  # type: ignore[attr-defined]


@pytest.mark.parametrize("newer", ["note x", "Yuki", "yes", "no", "zzzz"])
def test_a_slow_question_is_voided_by_a_newer_input(client: TestClient, newer: str) -> None:
    me = session_of(client)

    async def both(pipeline: Any) -> tuple[CommandResult, CommandResult]:
        slow = asyncio.create_task(pipeline.run_text("ponder slowly", source="typed", session=me))
        await module().asking.wait()
        await pipeline.run_text(newer, source="typed", session=me)
        module().answer_now.set()
        return await slow, await pipeline.run_text("yes", source="typed", session=me)

    slow, later = run(client, both)
    assert (slow.status, slow.confirm) == ("cancelled", None)
    assert later.reply == "There is nothing to confirm."
    assert calls() == []


def test_a_slow_command_does_not_cancel_the_question_of_a_newer_one(client: TestClient) -> None:
    me = session_of(client)

    async def both(pipeline: Any) -> CommandResult:
        older = asyncio.create_task(pipeline.run_text("note x", source="typed", session=me, link=PAGE))
        newer = asyncio.create_task(pipeline.run_text("launch rocket", source="typed", session=me, link=PAGE))
        _, asked = await asyncio.gather(older, newer)
        result: CommandResult = await pipeline.run_text(
            "yes", source="typed", session=me, link=PAGE, shown=asked.confirm.id
        )
        return result

    assert run(client, both).reply == "Launched."


def test_two_yeses_at_once_run_once(client: TestClient) -> None:
    confirm_id = say(client, "launch rocket")["confirm"]["id"]

    me = session_of(client)

    async def both(pipeline: Any) -> Any:
        return await asyncio.gather(
            pipeline.answer(confirm_id, True, session=me),
            pipeline.answer(confirm_id, True, session=me),
            pipeline.run_text("yes", source="typed", session=me),
            return_exceptions=True,
        )

    first, second, typed = list(run(client, both))
    assert first.status == "ok"
    assert isinstance(second, ConfirmationNotFound)
    assert typed.reply == "There is nothing to confirm."
    assert calls() == [("launch",)]


@pytest.mark.parametrize("after", [-5, 0])
def test_a_spoken_yes_recorded_before_the_question_does_not_count(client: TestClient, after: float) -> None:
    say_on_page(client, "launch rocket")
    early = voice(client, "yes", after=after)
    assert (early.status, early.confirm is not None) == ("confirm", True)
    assert "hadn't asked" in early.reply
    assert calls() == []
    assert voice(client, "yes").status == "ok"


def test_a_spoken_yes_of_unknown_length_does_not_count(client: TestClient) -> None:
    say_on_page(client, "launch rocket")
    assert voice(client, "yes", speech_seconds=None).status == "confirm"
    assert calls() == []


def test_a_short_spoken_no_counts(client: TestClient) -> None:
    say_on_page(client, "launch rocket")
    assert voice(client, "no", speech_seconds=0.2).status == "cancelled"


def test_short_reply(client: TestClient) -> None:
    def short(seconds: float) -> Any:
        def reply(pipeline: Any) -> Any:
            return pipeline.short_reply(seconds, session=session_of(client), link=PAGE, shown=on_screen(client))

        return run(client, reply)

    assert short(0.3) is None  # nothing pending
    asked = say_on_page(client, PLAN)["confirm"]["id"]
    assert short(1.0) is None
    result = short(0.3)
    assert (result.status, result.confirm.id, result.touches, result.heard) == ("confirm", asked, False, None)
    assert "Tap" in result.reply
    row = history(client)[0]
    assert (row["heard_text"], row["result"], row["source"]) == (
        "plan {event} on {day} at {time}",
        "(private)",
        "voice",
    )
    assert tap(client, asked, "yes").status_code == 200


@pytest.mark.parametrize(
    ("said", "stored"),
    [
        ("peek zzzz marker qqqq", None),  # not understood, and it starts like a private command
        ("Jarvis, whisper", "whisper {text}"),
        ("plan marker", "plan {event} on {day} at {time}"),  # a suggestion of a private phrase
        ("plan marker on someday at 5 pm", "plan {event} on {day} at {time}"),
        ("zzzz marker", "zzzz marker"),  # other unclear input is shown in history (R-108)
    ],
)
def test_words_that_may_be_private_are_not_stored(client: TestClient, said: str, stored: str | None) -> None:
    say(client, said)
    row = history(client)[0]
    assert row["heard_text"] == stored
    assert stored or "marker" not in str(row)


def test_private_speech_without_a_name_is_not_stored(client: TestClient) -> None:
    voice(client, "whisper marker")
    assert history(client)[0]["heard_text"] is None


@pytest.mark.parametrize(
    ("said", "personality"),
    [
        ("Friday night, note x", "friday_night"),
        ("Friday, note x", "friday"),
        ("Friday,note x", "friday"),
        ("Fridays note x", "jarvis"),
        ("Fri day note x", "jarvis"),
    ],
)
def test_the_wake_name_is_whole_words_and_the_longest_wins(client: TestClient, said: str, personality: str) -> None:
    registry = client.app.state.personalities  # type: ignore[attr-defined]
    jarvis = registry.get("jarvis")
    # Added here directly: the folder check would refuse two names so much alike.
    registry._loaded["friday"] = replace(jarvis, id="friday", name="Friday")
    registry._loaded["friday_night"] = replace(jarvis, id="friday_night", name="Friday Night")
    assert say(client, said)["personality"] == personality
