"""Edges of wake names, confirmations, local days and failing handlers (contracts sections 4 to 6)."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.pipeline import CommandResult
from tests.fakes.app import FakeClock, add_skill, history, local_client, query, say, session_of, settings_for
from tests.fakes.demo_skill import calls, with_demo
from tests.fakes.page import PAGE, on_screen, say_on_page

ODD_MANIFEST = """
name: odd
actions:
  number:
    phrases: ["give a number"]
  doubt:
    phrases: ["doubt everything"]
    confirm: true
"""
ODD_HANDLER = """
async def number(ctx):
    return 7


async def confirm_doubt(ctx):
    raise RuntimeError("secret-marker")


async def doubt(ctx):
    return "Doubted."
"""


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(tmp_path: Path, clock: FakeClock) -> Iterator[TestClient]:
    skills = with_demo(tmp_path)
    add_skill(skills, "odd", ODD_MANIFEST, ODD_HANDLER)
    with local_client(create_app(settings_for(tmp_path, skills_dir=skills), clock=clock)) as running:
        yield running


def tap(client: TestClient, confirm_id: str, answer: str = "yes") -> Any:
    return client.post("/api/confirm", json={"id": confirm_id, "answer": answer})


def spoken_yes(client: TestClient, clock: FakeClock, speech_seconds: float) -> CommandResult:
    assert client.portal is not None
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def run() -> CommandResult:
        result: CommandResult = await pipeline.run_text(
            "yes",
            source="voice",
            session=session_of(client),
            link=PAGE,
            shown=on_screen(client),
            speech_seconds=speech_seconds,
            recorded_at=clock.utcnow() + timedelta(seconds=1),
        )
        return result

    return client.portal.call(run)


@pytest.mark.parametrize(("seconds", "status"), [(0.999, "confirm"), (1.0, "ok")])
def test_the_shortest_spoken_yes_that_counts(client: TestClient, clock: FakeClock, seconds: float, status: str) -> None:
    say_on_page(client, "launch rocket")
    assert spoken_yes(client, clock, seconds).status == status
    assert len(calls()) == (status == "ok")


@pytest.mark.parametrize(("wait", "code"), [(59.999, 200), (60, 404)])
def test_the_question_lasts_up_to_its_expiry(client: TestClient, clock: FakeClock, wait: float, code: int) -> None:
    asked = say(client, "launch rocket")["confirm"]["id"]
    clock.advance(wait)
    assert tap(client, asked).status_code == code
    assert len(calls()) == (code == 200)


def test_a_typed_yes_after_expiry_runs_nothing(client: TestClient, clock: FakeClock) -> None:
    say(client, "launch rocket")
    clock.advance(61)
    assert say(client, "yes")["reply"] == "There is nothing to confirm."
    assert calls() == []


def test_a_wrong_id_leaves_the_question_answerable(client: TestClient) -> None:
    asked = say(client, "launch rocket")["confirm"]["id"]
    assert tap(client, "not-the-id").status_code == 404
    assert tap(client, asked).status_code == 200
    assert calls() == [("launch",)]


def test_a_second_question_replaces_the_first(client: TestClient) -> None:
    first = say(client, "launch rocket")["confirm"]["id"]
    second = say(client, "launch rocket")["confirm"]["id"]
    assert tap(client, first).status_code == 404
    assert tap(client, second).status_code == 200
    assert calls() == [("launch",)]


@pytest.mark.parametrize("said", ["yes please", "yes yes", "no!!! wait", "", "Jarvis"])
def test_nearly_an_answer_cancels_and_runs_nothing(client: TestClient, said: str) -> None:
    asked = say(client, "launch rocket")["confirm"]["id"]
    say(client, said)
    assert tap(client, asked).status_code == 404
    assert calls() == []


@pytest.mark.parametrize("said", ["YES!", "  yes.  ", "Jarvis... yes?"])
def test_punctuation_and_case_do_not_change_an_answer(client: TestClient, said: str) -> None:
    say_on_page(client, "launch rocket")
    assert say_on_page(client, said)["status"] == "ok"
    assert calls() == [("launch",)]


@pytest.mark.parametrize("said", ["Jarvisnote milk", "Jarvis's note milk", "Jarv note milk"])
def test_a_wake_name_is_never_part_of_a_word(client: TestClient, said: str) -> None:
    assert say(client, said)["status"] != "ok"
    assert query(client, "SELECT * FROM notes") == []


def test_full_width_and_dash_punctuation_after_the_name(client: TestClient) -> None:
    assert say(client, "Jarvis\uff0c\u2014 note milk")["status"] == "ok"
    assert query(client, "SELECT text FROM notes") == [{"text": "milk"}]


def test_text_of_only_symbols_is_kept_as_said(client: TestClient) -> None:
    assert say(client, "note \U0001f44d")["status"] == "ok"
    assert query(client, "SELECT text FROM notes") == [{"text": "\U0001f44d"}]


@pytest.mark.parametrize("command", ["give a number", "doubt everything"])
def test_a_misbehaving_handler_is_an_error_and_nothing_is_left_pending(client: TestClient, command: str) -> None:
    result = say(client, command)
    assert (result["status"], result["confirm"]) == ("error", None)
    assert result["reply"] == "Something went wrong with the odd skill."
    assert "secret-marker" not in history(client)[0]["result"]
    assert say(client, "yes")["reply"] == "There is nothing to confirm."
    assert say(client, "note still works")["status"] == "ok"


def test_days_are_counted_from_the_local_date(client: TestClient, clock: FakeClock) -> None:
    clock.moment = datetime(2027, 2, 28, 18, 45, tzinfo=UTC)  # 00:15 on 1 March in Kolkata
    asked = say(client, "plan x tomorrow at midnight")
    assert asked["reply"] == "Plan x on 2027-03-02 at 00:00:00?"
    tap(client, asked["confirm"]["id"])
    assert calls() == [("plan", "x", date(2027, 3, 2), time(0))]


def test_midnight_already_passed_today_is_refused(client: TestClient, clock: FakeClock) -> None:
    clock.moment = datetime(2027, 2, 28, 18, 45, tzinfo=UTC)
    result = say(client, "plan x today at midnight")
    assert (result["status"], result["confirm"]) == ("error", None)
    assert "passed" in result["reply"]


def test_a_lone_surrogate_is_not_a_server_error(client: TestClient) -> None:
    """Valid JSON that is not valid text: a bad request at worst, never a 500."""
    response = client.post(
        "/api/command", content=b'{"text": "note a \\ud800 b"}', headers={"Content-Type": "application/json"}
    )
    assert response.status_code < 500, response.text
