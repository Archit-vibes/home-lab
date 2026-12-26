"""Crashes and orderly stops at bad moments: the database stays sound and nothing runs twice (R-135)."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import httpx
import pytest
from websockets.exceptions import ConnectionClosed

from tests.integration.harness import Server, wait_until


def come_back(server: Server) -> None:
    server.start()
    assert server.http.get("/api/health").json()["status"] == "ok"
    server.assert_intact()
    assert server.say("what time is it")["status"] == "ok"


@pytest.mark.parametrize("path", ["http", "websocket"])
def test_a_crash_in_the_middle_of_a_command(server: Server, path: str) -> None:
    server.say("note before")
    with ThreadPoolExecutor(1) as pool:
        if path == "http":
            waiting = pool.submit(server.say, "slow job")
        else:
            page = server.socket()
            page.say("slow", "slow job")
        server.reached("job")
        server.kill()
        if path == "http":
            with pytest.raises(httpx.TransportError):
                waiting.result()
        else:
            with pytest.raises(ConnectionClosed):
                page.receive()
    server.open("job")  # a second run would get through and show
    come_back(server)
    assert server.runs("job") == ["began"]
    assert server.notes() == ["before"]
    assert "slow job" not in [row[0] for row in server.history()]
    assert server.say("slow job")["reply"] == "job is done."  # asked again, it runs again
    assert server.runs("job") == ["began", "began", "ended"]


def test_a_crash_inside_a_transaction_leaves_no_half(server: Server) -> None:
    page = server.socket()
    page.say("c1", "halves pair")
    server.reached("pair")
    server.kill()
    server.open("pair")
    come_back(server)
    assert server.runs("pair") == []
    assert server.say("halves pair")["reply"] == "pair is whole."
    assert server.runs("pair") == ["first half", "second half"]


@pytest.mark.parametrize("orderly", [False, True])
def test_a_restart_with_a_question_open(server: Server, orderly: bool) -> None:
    question = server.say("launch rocket")["confirm"]["id"]
    if orderly:
        assert server.stop() == 0
    else:
        server.kill()
    server.start()
    server.assert_intact()
    assert server.confirm(question).status_code == 404
    assert server.say("yes")["reply"] == "There is nothing to confirm."
    assert server.runs("rocket") == []
    again = server.say("launch rocket")["confirm"]["id"]
    assert server.confirm(again).status_code == 200
    assert server.runs("rocket") == ["launched"]


def test_a_crash_while_a_question_is_being_made(server: Server) -> None:
    page = server.socket()
    page.say("c1", "ponder fate")
    server.reached("fate")
    server.kill()
    server.open("fate")
    come_back(server)
    assert server.say("yes")["reply"] == "There is nothing to confirm."
    assert server.runs("fate") == []


def test_a_crash_right_after_the_answer_loses_nothing(server: Server) -> None:
    for n in range(4):
        reply = server.say(f"note {n}") if n % 2 else server.socket().ask("c1", f"note {n}")
        assert reply["reply"] == "Noted."
        server.restart()
    server.assert_intact()
    assert server.notes() == ["0", "1", "2", "3"]
    assert [row[0] for row in server.history()] == ["note 0", "note 1", "note 2", "note 3"]


def test_a_crash_under_load_keeps_every_answered_note_once(server: Server) -> None:
    page = server.socket()
    for n in range(200):
        page.say(str(n), f"note {n}")
    answered = {page.receive()["heard"].removeprefix("note ") for _ in range(20)}
    server.kill()
    come_back(server)
    kept = server.notes()
    assert answered <= set(kept)
    assert len(kept) == len(set(kept))


@pytest.mark.parametrize("path", ["http", "websocket"])
def test_an_orderly_stop_lets_a_running_command_finish(server: Server, path: str) -> None:
    page = server.socket()
    with ThreadPoolExecutor(1) as pool:
        if path == "http":
            waiting = pool.submit(server.say, "slow job")
        else:
            page.say("slow", "slow job")
        server.reached("job")
        server.begin_stop()
        assert page.close_code() == 1012  # "restarting": the page connects again
        server.open("job")
        if path == "http":
            assert waiting.result()["reply"] == "job is done."
        assert server.finish_stop() == 0
    assert server.runs("job") == ["began", "ended"]
    assert server.history() == [("slow job", "lab.slow", "job is done.", "ok", "typed")]
    come_back(server)
    assert server.runs("job") == ["began", "ended"]


def test_built_in_phrases_are_not_added_again(server: Server) -> None:
    """The user's edits and deletions of built-in phrases outlive restarts (D-013)."""
    server.stop()
    before = server.rows("SELECT count(*) FROM commands")
    with closing(sqlite3.connect(server.data_dir / "jarvis.db")) as database, database:
        database.execute("UPDATE commands SET deleted = 1 WHERE phrase = 'who answers'")
        database.execute(
            "UPDATE commands SET phrase = 'jot {text}', phrase_key = 'jot {text}' WHERE phrase = 'note {text}'"
        )
    for _ in range(2):
        server.start()
        assert server.say("who answers")["status"] == "unknown"
        assert server.say("note old phrase")["status"] != "ok"
        assert server.say("jot new phrase")["reply"] == "Noted."
        server.kill()
    assert server.rows("SELECT count(*) FROM commands") == before


def test_a_transaction_given_up_early_does_not_lose_later_notes(server: Server) -> None:
    """TI-01. A skill with a time limit of its own is cancelled as its transaction begins.

    Notes saved afterwards were answered "Noted." and must be on disk, also after a crash.
    """
    assert server.say("impatient one")["reply"] == "Gave up."
    assert server.say("note after")["reply"] == "Noted."
    server.kill()
    server.start()
    assert server.notes() == ["after"]


def test_another_program_holding_the_database_briefly_is_waited_for(server: Server) -> None:
    page = server.socket()
    page.alive()
    with closing(sqlite3.connect(server.data_dir / "jarvis.db", isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        page.say("c1", "note patient")
        assert page.alive()  # the server itself is not held up
        other.execute("COMMIT")
    assert page.receive()["reply"] == "Noted."
    wait_until(lambda: server.notes() == ["patient"], "the note was stored")
