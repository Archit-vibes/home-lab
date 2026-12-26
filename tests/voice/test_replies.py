"""Spoken replies over the WebSocket, with a fake voice."""

import json
import threading
import time
from typing import Any

import pytest

from core.voice.sentences import MAX_CHARS, sentences
from tests.fakes.app import history, query

from .conftest import App
from .socket import answer, audio, connect

FIVE = "note One. Two! Three? Four… Five."


def say(socket: Any, id: str, text: str) -> None:
    socket.send_json({"type": "text", "id": id, "text": text})


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("One. Two! Three?\nFour", ["One.", "Two!", "Three?", "Four"]),
        ('She said "go." Then left.', ['She said "go."', "Then left."]),
        ("It is 5.30 pm. Fine.", ["It is 5.30 pm.", "Fine."]),
        ("... ?! \n\n", []),
        ("", []),
    ],
)
def test_sentences(text: str, expected: list[str]) -> None:
    assert sentences(text) == expected


def test_a_long_sentence_is_cut_at_a_comma_then_a_space_then_anywhere() -> None:
    assert sentences("aaaa, bbbb cccc", limit=8) == ["aaaa,", "bbbb", "cccc"]
    assert sentences("abcdefghij", limit=4) == ["abcd", "efgh", "ij"]
    words = "word " * 400
    pieces = sentences(words)
    assert max(map(len, pieces)) <= MAX_CHARS and " ".join(pieces) == words.strip()


def test_one_frame_for_each_sentence_in_order(app: App) -> None:
    with connect(app.client) as socket:
        say(socket, "c1", FIVE)
        answer(socket, "c1")
        say(socket, "c2", "read my last note")
        reply = answer(socket, "c2")["reply"]
        frames = []
        while True:
            message = socket.receive_json()
            if message["type"] == "audio":
                data = socket.receive_bytes()
                if message["id"] == "c2":
                    frames.append((message["seq"], data))
            elif message["id"] == "c2":
                assert message == {"type": "audio.end", "id": "c2", "ok": True}
                break
    assert frames == [(seq, b"RIFF" + piece.encode()) for seq, piece in enumerate(sentences(reply))]
    assert len(frames) >= 5


def test_the_first_audio_arrives_before_the_last_sentence_is_made(app: App) -> None:
    release = threading.Event()

    def hold(text: str) -> None:
        if text != "Noted.":
            assert release.wait(5), "the earlier sentence was never received"

    with connect(app.client) as socket:
        say(socket, "c1", FIVE)
        answer(socket, "c1")
        audio(socket, "c1")
        app.synth.said.clear()
        app.synth._before = lambda text: hold(text) if app.synth.said else None
        say(socket, "c2", "read my last note")
        answer(socket, "c2")
        assert socket.receive_json()["seq"] == 0
        socket.receive_bytes()
        assert len(app.synth.said) == 1  # the rest is still to be made
        release.set()
        for seq in range(1, 5):
            assert socket.receive_json()["seq"] == seq
            socket.receive_bytes()


def test_bl09_each_frame_follows_its_own_header(app: App) -> None:
    app.synth._before = lambda text: time.sleep(0.02)
    with connect(app.client) as socket:
        say(socket, "c0", FIVE)
        answer(socket, "c0")
        audio(socket, "c0")
        say(socket, "a", "read my last note")
        say(socket, "b", "what time is it")
        replies: dict[str, str] = {}
        frames: dict[str, list[bytes]] = {"a": [], "b": []}
        done: set[str] = set()
        while done != {"a", "b"}:
            message = json.loads(socket.receive()["text"])  # a frame without a header would fail here
            if message["type"] == "result":
                replies[message["id"]] = message["reply"]
            elif message["type"] == "audio":
                frames[message["id"]].append(socket.receive_bytes())
            else:
                done.add(message["id"])
    for id, reply in replies.items():
        assert frames[id] == [b"RIFF" + piece.encode() for piece in sentences(reply)]


def test_a_failing_voice_still_shows_the_text_and_runs_once(app: App) -> None:
    app.synth.fail = True
    with connect(app.client) as socket:
        say(socket, "c1", "note buy milk")
        assert answer(socket, "c1")["status"] == "ok"
        assert socket.receive_json() == {"type": "audio.end", "id": "c1", "ok": False}
    assert [row["text"] for row in query(app.client, "SELECT text FROM notes")] == ["buy milk"]
    assert len(history(app.client)) == 1


def test_a_missing_voice_says_nothing(app: App) -> None:
    app.synth.missing = True
    with connect(app.client) as socket:
        say(socket, "c1", "what time is it")
        answer(socket, "c1")
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
