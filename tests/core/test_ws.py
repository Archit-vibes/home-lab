"""Framing, limits and locking of `/api/ws` (contracts section 8)."""

import asyncio
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core import auth, voice, ws
from core.app import create_app
from core.config import Config, LimitsConfig
from core.pipeline import CommandResult
from tests.fakes.app import FakeClock, history, local_client, query, settings_for
from tests.fakes.demo_skill import calls, with_demo


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    config = Config(limits=LimitsConfig(text_chars=50, clip_bytes=10))
    app = create_app(settings_for(tmp_path, config=config, skills_dir=with_demo(tmp_path)), clock=FakeClock())
    with local_client(app) as running:
        yield running


def connect(client: TestClient, **headers: str) -> Any:
    sent = {"Origin": "http://127.0.0.1:8000", "Host": "127.0.0.1:8000"} | headers
    return client.websocket_connect("/api/ws", headers=sent)


def close_code(socket: Any) -> int:
    with pytest.raises(WebSocketDisconnect) as closed:
        socket.receive_json()
    return int(closed.value.code)


def test_typed_command_confirm_and_ping(client: TestClient) -> None:
    with connect(client) as socket:
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
        socket.send_json({"type": "text", "id": "c1", "text": "launch rocket"})
        asked = socket.receive_json()
        assert (asked["type"], asked["id"], asked["status"]) == ("result", "c1", "confirm")
        socket.send_json({"type": "confirm", "id": "c2", "confirm_id": asked["confirm"]["id"], "answer": "yes"})
        assert socket.receive_json()["reply"] == "Launched."
        socket.send_json({"type": "confirm", "id": "c3", "confirm_id": asked["confirm"]["id"], "answer": "yes"})
        assert socket.receive_json() == {
            "type": "error",
            "id": "c3",
            "code": "bad_request",
            "message": "That question has expired.",
        }
    assert calls() == [("launch",)]


@pytest.mark.parametrize(
    "frame",
    [
        "not json",
        "[1]",
        "[" * 500,
        '{"type": "text", "text": "x"}',
        '{"type": "text", "id": 5, "text": "x"}',
        '{"type": "text", "id": "' + "i" * 65 + '", "text": "x"}',
        '{"type": "text", "id": "c", "text": 5}',
        '{"type": "confirm", "id": "c", "confirm_id": "x", "answer": "maybe"}',
        '{"type": "other", "id": "c"}',
        '{"type": "clip.end", "id": "c"}',
        '{"type": "clip.start", "id": "c", "mime": "audio/ogg", "source": "phone"}',
        '{"type": "clip.start", "id": "c", "mime": "audio/webm", "source": "tv"}',
    ],
)
def test_bad_messages_leave_the_socket_open(client: TestClient, frame: str) -> None:
    with connect(client) as socket:
        socket.send_text(frame)
        assert socket.receive_json()["code"] == "bad_request"
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}


def test_limits(client: TestClient) -> None:
    with connect(client) as socket:
        socket.send_json({"type": "text", "id": "c1", "text": "note " + "a" * 46})
        assert (socket.receive_json()["code"]) == "too_large"
        socket.send_text("x" * 2000)
        assert (socket.receive_json()["code"]) == "too_large"
        socket.send_json({"type": "clip.start", "id": "c2", "mime": "audio/webm;codecs=opus", "source": "phone"})
        socket.send_bytes(b"x" * 11)
        assert socket.receive_json() == {
            "type": "error",
            "id": "c2",
            "code": "too_large",
            "message": "That clip is too large.",
        }
        socket.send_bytes(b"x")  # the rest of a dropped clip is ignored
        socket.send_json({"type": "clip.end", "id": "c2"})
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}


def test_the_stub_refuses_clips(client: TestClient) -> None:
    with connect(client) as socket:
        socket.send_bytes(b"x")
        assert socket.receive_json()["message"] == "No clip is open."
        start = {"type": "clip.start", "id": "c1", "mime": "audio/mp4", "source": "laptop"}
        socket.send_json(start)
        socket.send_json(start | {"id": "c2"})
        assert socket.receive_json()["message"] == "One clip at a time."
        socket.send_json({"type": "clip.cancel", "id": "c1"})
        socket.send_json(start)
        socket.send_bytes(b"abc")
        socket.send_json({"type": "clip.end", "id": "c1"})
        error = socket.receive_json()
        assert (error["id"], error["code"]) == ("c1", "bad_request")
    assert history(client) == []


class Gateway(voice.VoiceGateway):
    def __init__(self, status: str = "ok", fail: bool = False) -> None:
        self.status = status
        self.fail = fail
        self.touches = True
        self.clips: list[tuple[bytes, str, datetime]] = []

    async def clip(
        self, data: bytes, mime: str, session: auth.Session, recorded_at: datetime, *, link: object = None
    ) -> CommandResult:
        self.clips.append((data, mime, recorded_at))
        return CommandResult(self.status, "heard", "jarvis", touches=self.touches)

    async def speak(self, result: CommandResult, send: voice.SendAudio) -> None:
        await send(0, True, b"filler")
        if self.fail:
            raise RuntimeError("synthesis")
        await send(1, False, b"words")


@pytest.mark.parametrize(("status", "touches"), [("ok", 1), ("rejected", 0), ("confirm", 0)])
def test_a_clip_is_answered_then_spoken_and_touches_unless_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, status: str, touches: int
) -> None:
    touched: list[auth.Session] = []

    async def touch(session: auth.Session) -> None:
        touched.append(session)

    monkeypatch.setattr(auth, "touch", touch)
    gateway = client.app.state.voice = Gateway(status)  # type: ignore[attr-defined]
    gateway.touches = status != "confirm"  # the too-short reply, given whatever the voice check said
    clock: FakeClock = client.app.state.clock  # type: ignore[attr-defined]
    began = clock.utcnow()
    with connect(client) as socket:
        socket.send_json({"type": "ping"})
        socket.receive_json()
        socket.send_json({"type": "clip.start", "id": "c1", "mime": "audio/webm", "source": "phone"})
        socket.send_bytes(b"ab")
        socket.send_bytes(b"cd")
        socket.send_json({"type": "ping"})
        socket.receive_json()
        clock.advance(5)
        socket.send_json({"type": "clip.end", "id": "c1"})
        assert socket.receive_json()["type"] == "result"
        assert socket.receive_json() == {
            "type": "audio",
            "id": "c1",
            "seq": 0,
            "filler": True,
            "mime": "audio/wav",
        }
        assert socket.receive_bytes() == b"filler"
        assert socket.receive_json()["seq"] == 1
        assert socket.receive_bytes() == b"words"
        assert socket.receive_json() == {"type": "audio.end", "id": "c1", "ok": True}
    assert gateway.clips == [(b"abcd", "audio/webm", began)]  # when recording began, not ended
    assert len(touched) == touches


def test_failed_speech_keeps_the_text(client: TestClient) -> None:
    client.app.state.voice = Gateway(fail=True)  # type: ignore[attr-defined]
    with connect(client) as socket:
        socket.send_json({"type": "text", "id": "c1", "text": "note x"})
        assert socket.receive_json()["reply"] == "Noted."
        socket.receive_json()
        socket.receive_bytes()
        assert socket.receive_json() == {"type": "audio.end", "id": "c1", "ok": False}


def test_a_refused_handshake_closes_with_its_code(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    with connect(client, Origin="http://evil.example") as socket:
        assert close_code(socket) == 4403
    with connect(client, Host="evil.example") as socket:
        assert close_code(socket) == 4403

    async def nobody(token: str | None) -> None:
        return None

    monkeypatch.setattr(auth, "authenticate", nobody)
    with connect(client) as socket:
        assert close_code(socket) == 4401


def test_locked_is_sent_when_the_session_ends(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    clock: FakeClock = client.app.state.clock  # type: ignore[attr-defined]
    ends = clock.utcnow() + timedelta(seconds=0.2)
    asked = 0

    async def authenticate(token: str | None) -> auth.Session | None:
        nonlocal asked
        asked += 1
        # The handshake and the first check see a session; at `expires_at` it is gone.
        return auth.Session("s", ends) if asked <= 2 else None

    monkeypatch.setattr(auth, "authenticate", authenticate)
    with connect(client) as socket:
        assert socket.receive_json() == {"type": "locked"}
        assert close_code(socket) == 4401


def test_a_message_after_the_session_ended_runs_nothing(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    live = True

    async def authenticate(token: str | None) -> auth.Session | None:
        return auth.Session("s", None) if live else None

    monkeypatch.setattr(auth, "authenticate", authenticate)
    with connect(client) as socket:
        socket.send_json({"type": "ping"})
        socket.receive_json()
        live = False
        socket.send_json({"type": "text", "id": "c1", "text": "note x"})
        assert socket.receive_json() == {"type": "locked"}
        assert close_code(socket) == 4401
    live = True
    assert query(client, "SELECT * FROM notes") == []


def test_a_command_is_not_lost_when_the_socket_drops(client: TestClient) -> None:
    with connect(client) as socket:
        socket.send_json({"type": "text", "id": "c1", "text": "note kept"})
        socket.send_json({"type": "ping"})
        socket.receive_json()  # the pong or the result: either way the command has been taken
    import time

    for _ in range(100):
        if query(client, "SELECT text FROM notes"):
            break
        time.sleep(0.02)
    assert query(client, "SELECT text FROM notes") == [{"text": "kept"}]


async def test_a_header_and_its_frame_are_never_split(client: TestClient) -> None:
    sent: list[str] = []

    async def send_json(message: dict[str, Any]) -> None:
        await asyncio.sleep(0)
        sent.append(message["id"])

    async def send_bytes(data: bytes) -> None:
        await asyncio.sleep(0)
        sent.append(data.decode())

    socket = SimpleNamespace(app=client.app, cookies=dict(client.cookies), send_json=send_json, send_bytes=send_bytes)
    connection = ws._Connection(socket, auth.Session("s", None))  # type: ignore[arg-type]
    await asyncio.gather(*(connection._send({"id": name}, name.encode()) for name in "abc"))
    assert sent == ["a", "a", "b", "b", "c", "c"]
