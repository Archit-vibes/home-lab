"""Limits, headers and peers at the edge (BS-25, BS-31, BS-32, TI-04, BL-34)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect
from uvicorn.config import Config as ServerConfig
from uvicorn.server import ServerState

from core import auth, main, peers, voice
from core.app import create_app
from core.config import Config, LimitsConfig
from core.pipeline import CommandResult
from tests.fakes.app import FakeClock, history, local_client, running, settings_for

HEADERS = {"Origin": "http://127.0.0.1:8000", "Host": "127.0.0.1:8000"}
PING = {"type": "ping"}


@contextmanager
def limited(tmp_path: Path, **limits: Any) -> Iterator[TestClient]:
    config = Config(limits=LimitsConfig(**limits))
    app = create_app(settings_for(tmp_path, config=config), clock=FakeClock())
    with local_client(app) as client:
        yield client


def connect(client: TestClient) -> Any:
    return client.websocket_connect("/api/ws", headers=HEADERS)


def start(clip: str) -> dict[str, str]:
    return {"type": "clip.start", "id": clip, "mime": "audio/webm", "source": "phone"}


def pong(socket: Any) -> None:
    socket.send_json(PING)
    assert socket.receive_json() == {"type": "pong"}


class Held(voice.VoiceGateway):
    """A transcription that lasts until the test lets it go."""

    def __init__(self) -> None:
        self.release: asyncio.Event | None = None

    async def clip(
        self, data: bytes, mime: str, session: auth.Session, recorded_at: datetime, *, link: object = None
    ) -> CommandResult:
        self.release = asyncio.Event()
        await self.release.wait()
        return CommandResult("ok", "heard", "jarvis")

    async def speak(self, result: CommandResult, send: voice.SendAudio) -> None:
        return None


def test_sockets_are_capped_and_a_closed_one_frees_its_place(tmp_path: Path) -> None:
    with limited(tmp_path, sockets=2) as client:
        with connect(client) as first, connect(client) as second:
            pong(first)
            pong(second)
            with connect(client) as third, pytest.raises(WebSocketDisconnect) as refused:
                third.receive_json()
            assert refused.value.code == 1013
            assert client.get("/api/health").status_code == 200
        with connect(client) as again:
            pong(again)


def test_open_clips_are_capped_across_sockets(tmp_path: Path) -> None:
    with limited(tmp_path, open_clips=1) as client, connect(client) as one, connect(client) as two:
        one.send_json(start("a"))
        pong(one)
        two.send_json(start("b"))
        refused = two.receive_json()
        assert (refused["id"], refused["code"]) == ("b", "bad_request")
        one.send_json({"type": "clip.cancel", "id": "a"})
        pong(one)
        two.send_json(start("b"))
        pong(two)  # accepted now


def test_a_clip_holds_its_place_until_it_is_transcribed_and_a_dropped_socket_frees_it(tmp_path: Path) -> None:
    with limited(tmp_path, open_clips=1) as client:
        gateway = client.app.state.voice = Held()  # type: ignore[attr-defined]
        with connect(client) as socket:
            socket.send_json(start("a"))
            socket.send_json({"type": "clip.end", "id": "a"})
            pong(socket)
            socket.send_json(start("b"))
            assert socket.receive_json()["id"] == "b"
            assert gateway.release
            assert client.portal
            client.portal.call(gateway.release.set)
            assert socket.receive_json()["id"] == "a"
            socket.send_json(start("c"))
            pong(socket)  # accepted, and left open when the socket goes
        with connect(client) as socket:
            socket.send_json(start("d"))
            pong(socket)


def test_a_clip_that_is_never_ended_is_dropped(tmp_path: Path) -> None:
    with limited(tmp_path, open_clips=1, clip_open_seconds=0.1) as client, connect(client) as socket:
        socket.send_json(start("a"))
        dropped = socket.receive_json()
        assert (dropped["id"], dropped["code"]) == ("a", "bad_request")
        socket.send_json(start("b"))
        pong(socket)


def test_commands_waiting_are_capped(tmp_path: Path) -> None:
    with limited(tmp_path, pending_commands=1) as client:
        gateway = client.app.state.voice = Held()  # type: ignore[attr-defined]
        with connect(client) as socket:
            socket.send_json(start("a"))
            socket.send_json({"type": "clip.end", "id": "a"})
            socket.send_json({"type": "text", "id": "b", "text": "what time is it"})
            refused = socket.receive_json()
            assert (refused["id"], refused["code"]) == ("b", "bad_request")
            assert gateway.release
            assert client.portal
            client.portal.call(gateway.release.set)
            assert socket.receive_json()["id"] == "a"
            socket.send_json({"type": "text", "id": "c", "text": "what time is it"})
            assert socket.receive_json()["status"] == "ok"


def test_escaped_text_within_the_limit_is_accepted(tmp_path: Path) -> None:
    """TI-04. An emoji written as JSON escapes takes twelve characters."""
    with limited(tmp_path) as client, connect(client) as socket:
        socket.send_text(json.dumps({"type": "text", "id": "c1", "text": "\U0001f600" * 2000}))
        assert socket.receive_json()["type"] == "result"


@pytest.mark.parametrize(
    ("message", "answered_id"),
    [
        ({"type": "text", "id": "c1", "text": "note \ud800"}, "c1"),
        ({"type": "text", "id": "c\ud800", "text": "note x"}, ""),
        ({"type": "nonsense", "id": "\ud800"}, ""),
        ({"type": "confirm", "id": "c1", "confirm_id": "\udc00", "answer": "yes"}, "c1"),
    ],
)
def test_half_an_emoji_is_a_bad_request(tmp_path: Path, message: dict[str, str], answered_id: str) -> None:
    """BL-34 on the WebSocket."""
    with running(tmp_path) as client:
        with connect(client) as socket:
            socket.send_text(json.dumps(message))
            answer = socket.receive_json()
            assert (answer["type"], answer["code"], answer["id"]) == ("error", "bad_request", answered_id)
            pong(socket)
        assert history(client) == []


@pytest.mark.parametrize(
    ("method", "path", "status", "cached"),
    [
        ("GET", "/api/health", 200, "no-store"),
        ("GET", "/api/personalities", 200, "no-store"),
        ("POST", "/api/command", 400, "no-store"),
        ("GET", "/api/nothing", 404, "no-store"),
        ("GET", "/", 200, "no-cache"),
    ],
)
def test_no_framing_and_no_stored_answers(tmp_path: Path, method: str, path: str, status: int, cached: str) -> None:
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>page</p>", encoding="utf-8")
    with running(tmp_path, web_dir=web) as client:
        response = client.request(method, path)
    assert response.status_code == status
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert response.headers["cache-control"] == cached


def test_refusals_carry_the_headers_too(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        response = client.get("/api/health", headers={"Host": "evil.example"})
    assert (response.status_code, response.headers["x-frame-options"]) == (403, "DENY")


@pytest.mark.parametrize(("in_container", "gateway"), [(True, "172.17.0.1"), (False, None)])
def test_the_gateway_is_trusted_only_in_a_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, in_container: bool, gateway: str | None
) -> None:
    """BS-32. Outside a container the default gateway is the LAN router."""
    marker = tmp_path / ".dockerenv"
    if in_container:
        marker.touch()
    monkeypatch.setattr(peers, "CONTAINER_MARKER", marker)
    table = tmp_path / "route"
    head = "Iface Destination Gateway Flags RefCnt Use Metric Mask"
    table.write_text(f"{head}\neth0 00000000 010011AC 0003 0 0 0 00000000\n", encoding="ascii")
    monkeypatch.setattr(peers, "ROUTE_TABLE", table)
    assert peers.default_gateway() == gateway


class Transport(asyncio.Transport):
    def __init__(self, peer: str) -> None:
        super().__init__({"peername": (peer, 50000), "sockname": ("127.0.0.1", 8000)})
        self.aborted = False

    def abort(self) -> None:
        self.aborted = True

    def is_closing(self) -> bool:
        return self.aborted


@pytest.mark.parametrize("cap", [1, 3])
async def test_connections_are_capped_with_room_kept_for_the_health_check(
    monkeypatch: pytest.MonkeyPatch, cap: int
) -> None:
    monkeypatch.setattr(main.Connections, "limits", LimitsConfig(connections=cap))

    async def app(scope: Any, receive: Any, send: Any) -> None:
        return None

    config, state = ServerConfig(app), ServerState()
    config.load()
    made: list[main.Connections] = []

    def open_from(peer: str) -> bool:
        protocol, transport = main.Connections(config, state, {}), Transport(peer)
        protocol.connection_made(transport)
        made.append(protocol)
        return not transport.aborted

    try:
        assert [open_from("172.18.0.1") for _ in range(cap + 3)] == [True] * cap + [False] * 3
        assert len(state.connections) == cap
        # The health check comes from loopback and still gets in; loopback is bounded as well.
        inside = [open_from("127.0.0.1") for _ in range(main.LOCAL_SPARE + 1)]
        assert inside == [True] * main.LOCAL_SPARE + [False]
    finally:
        for protocol in made:
            protocol._disarm()


@pytest.mark.parametrize(
    "limits",
    [
        {"connections": 0},
        {"sockets": 0},
        {"open_clips": 0},
        {"body_seconds": 0},
        {"header_seconds": 0},
        {"open_body_bytes": 65_536},  # less than one clip
        {"open_body_bytes": 100, "clip_bytes": 100, "image_bytes": 100},  # less than one ordinary body
    ],
)
def test_a_limit_that_would_refuse_everything_is_refused_at_start(limits: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        LimitsConfig(**limits)
