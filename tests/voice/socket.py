"""Talking to `/api/ws` as the page does."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient

from tests.fakes.app import ORIGIN
from tests.fakes.speech import recording


def connect(client: TestClient) -> Any:
    return client.websocket_connect("/api/ws", headers={"Origin": ORIGIN, "Host": "127.0.0.1:8000"})


def start(socket: Any, id: str, mime: str = "audio/mp4") -> None:
    socket.send_json({"type": "clip.start", "id": id, "mime": mime, "source": "phone"})


def end(socket: Any, id: str, data: bytes) -> None:
    for at in range(0, len(data), 4096):
        socket.send_bytes(data[at : at + 4096])
    socket.send_json({"type": "clip.end", "id": id})


def speak(socket: Any, id: str, data: bytes | None = None, mime: str = "audio/mp4") -> dict[str, Any]:
    """Send one clip and return its answer: a result or an error."""
    start(socket, id, mime)
    end(socket, id, recording(mime) if data is None else data)
    return answer(socket, id)


def typed(socket: Any, id: str, text: str) -> dict[str, Any]:
    socket.send_json({"type": "text", "id": id, "text": text})
    return answer(socket, id)


def answer(socket: Any, id: str) -> dict[str, Any]:
    while True:
        message = socket.receive()
        if message.get("text") is None:
            continue  # audio of an earlier reply
        body: dict[str, Any] = json.loads(message["text"])
        if body["type"] in ("result", "error") and body["id"] == id:
            return body


def audio(socket: Any, id: str) -> tuple[list[bytes], bool]:
    """The frames of one reply and `ok` from its `audio.end`."""
    frames: list[bytes] = []
    while True:
        header = socket.receive_json()
        assert header["id"] == id
        if header["type"] == "audio.end":
            return frames, header["ok"]
        assert (header["type"], header["seq"], header["mime"]) == ("audio", len(frames), "audio/wav")
        frames.append(socket.receive_bytes())
