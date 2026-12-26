"""Wake names, confirmations and history (contracts section 6)."""

from collections.abc import Iterator
from datetime import date, time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core import auth
from core.app import create_app
from core.pipeline import CommandResult, ConfirmationNotFound
from tests.fakes.app import FakeClock, history, local_client, query, say, settings_for
from tests.fakes.demo_skill import calls, with_demo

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


def voice(client: TestClient, text: str, clip_seconds: float = 3, session: str = "local") -> CommandResult:
    assert client.portal is not None
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def run() -> CommandResult:
        result: CommandResult = await pipeline.run_text(
            text, source="voice", session=auth.Session(session, None), clip_seconds=clip_seconds
        )
        return result

    return client.portal.call(run)


def test_a_question_runs_nothing_until_yes_and_then_once(client: TestClient) -> None:
    asked = say(client, PLAN)
    assert asked["status"] == "confirm"
    assert asked["reply"] == "Plan dentist on 2027-01-04 at 17:00:00?"
    assert asked["confirm"]["expires_at"] == "2027-01-01T04:31:00Z"
    assert calls() == []
    assert say(client, "Yes.")["reply"] == "Planned dentist."
    assert say(client, "yes")["reply"] == "There is nothing to confirm."
    assert tap(client, asked["confirm"]["id"], "yes").status_code == 404
    assert calls() == [PLANNED]


def test_tapping_yes_runs_once(client: TestClient) -> None:
    confirm_id = say(client, "launch rocket")["confirm"]["id"]
    assert tap(client, confirm_id, "yes").json()["reply"] == "Launched."
    assert tap(client, confirm_id, "yes").status_code == 404
    assert calls() == [("launch",)]


def test_no_runs_nothing(client: TestClient) -> None:
    for answer in ("tap", "typed"):
        confirm_id = say(client, "launch rocket")["confirm"]["id"]
        result = tap(client, confirm_id, "no").json() if answer == "tap" else say(client, "Jarvis, no")
        assert (result["status"], result["reply"]) == ("cancelled", "Cancelled. Nothing was done.")
        assert say(client, "yes")["reply"] == "There is nothing to confirm."
    assert calls() == []
    assert say(client, "no")["reply"] == "There is nothing to confirm."


@pytest.mark.parametrize("other", ["maybe", "note x", "Jarvis", "zzzz qqqq"])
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
    asked = say(client, "launch rocket")["confirm"]["id"]
    short = voice(client, "Yes.", clip_seconds=0.4)
    assert short.status == "confirm"
    assert short.confirm is not None and short.confirm.id == asked
    assert "Tap" in short.reply
    assert calls() == []
    assert tap(client, asked, "yes").json()["reply"] == "Launched."
    assert calls() == [("launch",)]


@pytest.mark.parametrize("spoken", ["yes", "Jarvis, yes."])
def test_a_spoken_yes_with_or_without_a_name(client: TestClient, spoken: str) -> None:
    say(client, "launch rocket")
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
    say(client, "note a  b!")
    say(client, "zzzz")
    say(client, PLAN)
    say(client, "no")
    client.portal.call(client.app.state.pipeline.record_rejected, auth.Session("local", None))  # type: ignore[union-attr,attr-defined]
    rows = [(r["heard_text"], r["action"], r["result"], r["status"], r["source"]) for r in history(client)]
    assert rows[::-1] == [
        ("note a  b!", "notes.add", "Noted.", "ok", "typed"),
        ("zzzz", None, "Sorry, I didn't understand that.", "unknown", "typed"),
        ("plan {event} on {day} at {time}", "demo.plan", "(private)", "confirm", "typed"),
        ("plan {event} on {day} at {time}", "demo.plan", "(private)", "cancelled", "typed"),
        (None, None, "rejected", "rejected", "voice"),
    ]


def test_a_private_action_keeps_its_summary_and_never_caches_audio(client: TestClient) -> None:
    say(client, PLAN)
    assert client.portal is not None
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def yes() -> CommandResult:
        result: CommandResult = await pipeline.run_text("yes", source="typed", session=auth.Session("local", None))
        return result

    result = client.portal.call(yes)
    assert result.fixed is False  # the handler said fixed=True
    assert history(client)[0]["result"] == "planned"
    assert history(client)[0]["heard_text"] == "plan {event} on {day} at {time}"


def test_a_command_survives_its_caller_going_away(client: TestClient) -> None:
    """A dropped connection neither cancels nor repeats a command."""
    import asyncio

    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def cancel_the_caller() -> None:
        caller = asyncio.create_task(
            pipeline.run_text("note kept", source="typed", session=auth.Session("local", None))
        )
        await asyncio.sleep(0)
        caller.cancel()
        await pipeline.close()

    assert client.portal is not None
    client.portal.call(cancel_the_caller)
    assert query(client, "SELECT text FROM notes") == [{"text": "kept"}]
