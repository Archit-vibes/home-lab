"""Questions before acting, across paths, connections and time."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest

from tests.integration.harness import Server, wait_until


@pytest.mark.parametrize("asked_on", ["http", "websocket"])
@pytest.mark.parametrize("answered_by", ["http button", "websocket button", "http text", "websocket text"])
@pytest.mark.parametrize("answer", ["yes", "no"])
def test_a_question_can_be_answered_on_any_path_once(
    shared: Server, asked_on: str, answered_by: str, answer: str
) -> None:
    name = f"{asked_on} {answered_by} {answer}"
    page = shared.socket()
    asked = shared.say(f"launch {name}") if asked_on == "http" else page.ask("c1", f"launch {name}")
    assert (asked["status"], asked["reply"], asked["action"]) == ("confirm", "Are you sure?", "lab.launch")
    assert shared.runs(name) == []
    question = asked["confirm"]["id"]
    if answered_by == "http button":
        result = shared.confirm(question, answer).json()
    elif answered_by == "websocket button":
        page.send("confirm", id="c2", confirm_id=question, answer=answer)
        result = page.receive()
    elif answered_by == "http text":
        result = shared.say(f"Jarvis, {answer}")
    else:
        result = page.ask("c2", answer)
    assert result["status"] == ("ok" if answer == "yes" else "cancelled")
    # A second yes, by button or by word, finds nothing to answer.
    late = shared.confirm(question)
    assert (late.status_code, late.json()["error"]["code"]) == (404, "not_found")
    page.send("confirm", id="c3", confirm_id=question, answer="yes")
    assert page.receive() == {
        "type": "error",
        "id": "c3",
        "code": "bad_request",
        "message": "That question has expired.",
    }
    assert page.ask("c4", "yes")["reply"] == "There is nothing to confirm."
    assert shared.runs(name) == (["launched"] if answer == "yes" else [])


def test_many_yeses_at_the_same_moment_run_it_once(server: Server) -> None:
    pages = [server.socket() for _ in range(4)]
    for round in range(5):
        name = f"rocket {round}"
        question = server.say(f"launch {name}")["confirm"]["id"]
        together = Barrier(8)

        def tap(index: int, question: str = question, together: Barrier = together) -> bool:
            page = pages[index % 4]
            together.wait()
            if index >= 4:
                return server.confirm(question).status_code == 200
            page.send("confirm", id="tap", confirm_id=question, answer="yes")
            return bool(page.receive()["type"] == "result")

        with ThreadPoolExecutor(8) as pool:
            assert sum(pool.map(tap, range(8))) == 1
        assert server.runs(name) == ["launched"]


def test_another_input_from_any_connection_cancels_the_question(server: Server) -> None:
    first, second = server.socket(), server.socket()
    question = first.ask("c1", "launch rocket")["confirm"]["id"]
    assert second.ask("c1", "what time is it")["status"] == "ok"
    assert server.confirm(question).status_code == 404
    assert first.ask("c2", "yes")["reply"] == "There is nothing to confirm."
    assert server.runs("rocket") == []


def test_a_new_question_replaces_the_old_one(server: Server) -> None:
    old = server.say("launch old")["confirm"]["id"]
    new = server.say("launch new")["confirm"]["id"]
    assert server.confirm(old).status_code == 404
    assert server.confirm(new).status_code == 200
    assert (server.runs("old"), server.runs("new")) == ([], ["launched"])


def test_a_wrong_id_leaves_the_question_open(server: Server) -> None:
    question = server.say("launch rocket")["confirm"]["id"]
    assert server.confirm("someone-elses").status_code == 404
    assert server.confirm(question).json()["status"] == "ok"
    assert server.runs("rocket") == ["launched"]


def test_a_question_expires(stopped: Server) -> None:
    stopped.config["confirm"] = {"expires_seconds": 1}
    stopped.start()
    asked = stopped.say("launch rocket")["confirm"]
    expires = datetime.fromisoformat(asked["expires_at"]) + timedelta(seconds=1)  # sent in whole seconds
    wait_until(lambda: datetime.now(UTC) > expires, "the question had expired")
    assert stopped.confirm(asked["id"]).status_code == 404
    assert stopped.say("yes")["reply"] == "There is nothing to confirm."
    assert stopped.runs("rocket") == []


def test_a_question_survives_a_lost_connection(server: Server) -> None:
    page = server.socket()
    question = page.ask("c1", "launch rocket")["confirm"]["id"]
    page.cut()
    again = server.socket()
    again.send("confirm", id="c1", confirm_id=question, answer="yes")
    assert again.receive()["reply"] == "rocket launched."
    assert server.runs("rocket") == ["launched"]


def test_a_newer_input_voids_a_question_still_being_made(server: Server) -> None:
    first, second = server.socket(), server.socket()
    first.say("slow", "ponder fate")
    server.reached("fate")
    assert second.ask("c1", "yes")["reply"] == "There is nothing to confirm."
    server.open("fate")
    late = first.receive()
    assert (late["id"], late["status"], late["confirm"]) == ("slow", "cancelled", None)
    assert first.ask("c2", "yes")["reply"] == "There is nothing to confirm."
    assert server.runs("fate") == []


def test_a_yes_survives_the_connection_that_gave_it(server: Server) -> None:
    server.open("fate")
    page = server.socket()
    question = page.ask("c1", "ponder fate")["confirm"]["id"]
    page.send("confirm", id="c2", confirm_id=question, answer="yes")
    page.send("ping")
    page.receive()  # the yes was read; its answer or the pong comes first
    page.cut()
    wait_until(lambda: server.runs("fate"), "the confirmed action had run")
    server.say("what time is it")
    assert server.runs("fate") == ["pondered"]
