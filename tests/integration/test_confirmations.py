"""Questions before acting, across paths, connections and time."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any

import pytest
from websockets.exceptions import ConnectionClosed

from tests.integration.harness import Server, Socket, wait_until

NOT_HERE = "That question was not asked here, so nothing was run. Please ask again."
NOTHING = "There is nothing to confirm."
NOT_SHOWN = "That question was not on your screen, so nothing was run. Please ask again."


def tap(page: Socket, question: str, answer: str = "yes", id: str = "tap") -> dict[str, Any]:
    page.send("confirm", id=id, confirm_id=question, answer=answer)
    return page.receive()


def expired(id: str = "tap") -> dict[str, str]:
    return {"type": "error", "id": id, "code": "bad_request", "message": "That question has expired."}


@pytest.mark.parametrize("asked_on", ["http", "websocket"])
@pytest.mark.parametrize(
    "answered_by", ["http button", "websocket button", "http text", "websocket text", "other websocket text"]
)
@pytest.mark.parametrize("answer", ["yes", "no"])
def test_a_question_can_be_answered_on_any_path_once(
    shared: Server, asked_on: str, answered_by: str, answer: str
) -> None:
    """D-064. A button names its question, so it answers on any path. A bare word does so only on the asking socket."""
    name = f"{asked_on} {answered_by} {answer}"
    page, other = shared.socket(), shared.socket()

    def ask() -> str:
        asked = shared.say(f"launch {name}") if asked_on == "http" else page.ask("c1", f"launch {name}")
        assert (asked["status"], asked["reply"], asked["action"]) == ("confirm", "Are you sure?", "lab.launch")
        return str(asked["confirm"]["id"])

    question = ask()
    assert shared.runs(name) == []
    if answered_by == "http button":
        result = shared.confirm(question, answer).json()
    elif answered_by == "websocket button":
        result = tap(page, question, answer, "c2")
    elif answered_by == "http text":
        result = shared.say(f"Jarvis, {answer}")
    else:
        result = (page if answered_by == "websocket text" else other).ask("c2", answer)
    right_path = answered_by.endswith("button") or (asked_on, answered_by) == ("websocket", "websocket text")
    if right_path:
        assert result["status"] == ("ok" if answer == "yes" else "cancelled")
    else:
        assert (result["status"], result["reply"], result["action"]) == ("unknown", NOT_HERE, None)
        assert result["confirm"] is None
    ran = ["launched"] if right_path and answer == "yes" else []
    assert shared.runs(name) == ran
    # A second yes, by button or by word, finds nothing to answer. After the wrong path the question is gone too.
    late = shared.confirm(question)
    assert (late.status_code, late.json()["error"]["code"]) == (404, "not_found")
    assert tap(page, question, id="c3") == expired("c3")
    assert page.ask("c4", "yes")["reply"] == NOTHING
    assert other.ask("c4", "yes")["reply"] == NOTHING
    assert shared.say("yes")["reply"] == NOTHING
    assert shared.runs(name) == ran
    if right_path:
        return
    # Asked again, the right path still works, once.
    question = ask()
    assert shared.runs(name) == []
    done = shared.confirm(question).json() if asked_on == "http" else page.ask("c5", "yes")
    assert (done["status"], done["reply"]) == ("ok", f"{name} launched.")
    assert shared.confirm(question).status_code == 404
    assert page.ask("c6", "yes")["reply"] == NOTHING
    assert shared.runs(name) == ["launched"]


@pytest.mark.parametrize("sent", ["no id", "a made-up id", "the id of an older question"])
def test_a_typed_yes_that_does_not_name_the_question_shown_runs_nothing(shared: Server, sent: str) -> None:
    """D-069, on the very connection that asked."""
    name = f"unshown {sent}"
    page = shared.socket()
    older = page.ask("c1", "launch older")["confirm"]["id"]
    question = page.ask("c2", f"launch {name}")["confirm"]["id"]
    shown = {"no id": None, "a made-up id": "made-up", "the id of an older question": older}[sent]
    result = page.ask("c3", "yes", shown=shown)
    assert (result["status"], result["reply"], result["action"], result["confirm"]) == (
        "unknown",
        NOT_SHOWN,
        None,
        None,
    )
    # The question is gone, so nothing later can answer it.
    assert page.ask("c4", "yes", shown=question)["reply"] == NOTHING
    assert tap(page, question, id="c5") == expired("c5")
    assert shared.confirm(question).status_code == 404
    assert (shared.runs(name), shared.runs("older")) == ([], [])
    page.ask("c6", f"launch {name}")
    assert page.ask("c7", "yes")["reply"] == f"{name} launched."
    assert shared.runs(name) == ["launched"]


def test_a_no_needs_no_id(shared: Server) -> None:
    """D-069 guards running; a no runs nothing."""
    page = shared.socket()
    question = page.ask("c1", "launch refused")["confirm"]["id"]
    assert page.ask("c2", "no", shown=None)["status"] == "cancelled"
    assert tap(page, question, id="c3") == expired("c3")
    assert shared.runs("refused") == []


def test_many_yeses_at_the_same_moment_run_it_once(shared: Server) -> None:
    pages = [shared.socket() for _ in range(4)]
    for round in range(5):
        name = f"rocket {round}"
        question = shared.say(f"launch {name}")["confirm"]["id"]
        together = Barrier(8)

        def tap_at_once(index: int, question: str = question, together: Barrier = together) -> bool:
            page = pages[index % 4]
            together.wait()
            if index >= 4:
                return shared.confirm(question).status_code == 200
            page.send("confirm", id="tap", confirm_id=question, answer="yes")
            return bool(page.receive()["type"] == "result")

        with ThreadPoolExecutor(8) as pool:
            assert sum(pool.map(tap_at_once, range(8))) == 1
        assert shared.runs(name) == ["launched"]


def test_another_input_from_any_connection_cancels_the_question(shared: Server) -> None:
    first, second = shared.socket(), shared.socket()
    question = first.ask("c1", "launch rocket")["confirm"]["id"]
    assert second.ask("c1", "what time is it")["status"] == "ok"
    assert shared.confirm(question).status_code == 404
    assert first.ask("c2", "yes")["reply"] == "There is nothing to confirm."
    assert shared.runs("rocket") == []


def test_a_new_question_replaces_the_old_one(shared: Server) -> None:
    old = shared.say("launch old")["confirm"]["id"]
    new = shared.say("launch new")["confirm"]["id"]
    assert shared.confirm(old).status_code == 404
    assert shared.confirm(new).status_code == 200
    assert (shared.runs("old"), shared.runs("new")) == ([], ["launched"])


def test_a_wrong_id_leaves_the_question_open(shared: Server) -> None:
    question = shared.say("launch rocket")["confirm"]["id"]
    assert shared.confirm("someone-elses").status_code == 404
    assert shared.confirm(question).json()["status"] == "ok"
    assert shared.runs("rocket") == ["launched"]


def test_a_question_expires(stopped: Server) -> None:
    stopped.config["confirm"] = {"expires_seconds": 1}
    stopped.start()
    asked = stopped.say("launch rocket")["confirm"]
    expires = datetime.fromisoformat(asked["expires_at"]) + timedelta(seconds=1)  # sent in whole seconds
    wait_until(lambda: datetime.now(UTC) > expires, "the question had expired")
    assert stopped.confirm(asked["id"]).status_code == 404
    assert stopped.say("yes")["reply"] == "There is nothing to confirm."
    assert stopped.runs("rocket") == []


def connect_again(server: Server) -> Socket:
    """With `limits.sockets: 1` there is room only once the server knows that the last connection is gone."""
    while True:
        page = server.socket()
        page.send("ping")
        try:
            assert page.receive() == {"type": "pong"}
            return page
        except ConnectionClosed as closed:
            assert closed.rcvd is not None and closed.rcvd.code == 1013, closed


@pytest.mark.parametrize("lost", ["cut", "closed"])
def test_a_question_is_cancelled_by_a_lost_connection(stopped: Server, lost: str) -> None:
    """D-064. Before it, the question survived (D-061)."""
    stopped.config["limits"] = {"sockets": 1}
    stopped.start()
    page = stopped.socket()
    question = page.ask("c1", "launch rocket")["confirm"]["id"]
    page.cut() if lost == "cut" else page.connection.close()
    again = connect_again(stopped)
    assert tap(again, question) == expired()
    assert stopped.confirm(question).status_code == 404
    assert again.ask("c2", "yes")["reply"] == NOTHING
    assert stopped.say("yes")["reply"] == NOTHING
    assert stopped.runs("rocket") == []
    question = again.ask("c3", "launch rocket")["confirm"]["id"]
    assert again.ask("c4", "yes")["reply"] == "rocket launched."
    assert tap(again, question) == expired()
    assert stopped.runs("rocket") == ["launched"]


def test_a_connection_lost_while_its_question_is_made_leaves_none(stopped: Server) -> None:
    """D-064."""
    stopped.config["limits"] = {"sockets": 1}
    stopped.start()
    page = stopped.socket()
    page.say("c1", "ponder fate")
    stopped.reached("fate")
    page.cut()
    again = connect_again(stopped)
    stopped.open("fate")
    wait_until(stopped.history, "the question was given up")
    assert [(row[0], row[3]) for row in stopped.history()] == [("ponder fate", "cancelled")]
    assert again.ask("c2", "yes")["reply"] == NOTHING
    assert stopped.runs("fate") == []


def test_a_newer_input_voids_a_question_still_being_made(shared: Server) -> None:
    first, second = shared.socket(), shared.socket()
    first.say("slow", "ponder fate")
    shared.reached("fate")
    assert second.ask("c1", "yes")["reply"] == "There is nothing to confirm."
    shared.open("fate")
    late = first.receive()
    assert (late["id"], late["status"], late["confirm"]) == ("slow", "cancelled", None)
    assert first.ask("c2", "yes")["reply"] == "There is nothing to confirm."
    assert shared.runs("fate") == []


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
