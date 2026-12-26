"""BS-33: a client that takes nothing is cut; one that reads slowly is not. A real uvicorn server, both loops.

`SelectorEventLoop` is what uvicorn runs in the Linux image (uvloop is not installed there), `ProactorEventLoop`
what it runs on Windows.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import socket
import struct
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

import pytest
import uvicorn

from core import main
from core.app import create_app
from core.config import Config, LimitsConfig
from tests.fakes.app import FakeClock, settings_for, sign_in_to_server

SEND_SECONDS = 1.0
WAIT = 15  # far beyond the limit set here, so that a missing limit fails instead of hanging
LOOPS: dict[str, Callable[[], asyncio.AbstractEventLoop]] = {"selector": asyncio.SelectorEventLoop}
if hasattr(asyncio, "ProactorEventLoop"):
    LOOPS["proactor"] = asyncio.ProactorEventLoop
BIG = bytes(range(256)) * 8192  # 2 MiB
SMALL = b"y" * 40_000  # two of them stay under the 64 KiB at which asyncio pauses the writer


@dataclass(frozen=True)
class Server:
    port: int
    uvicorn: uvicorn.Server
    cookie: str  # of a real session: the socket needs one

    def client(self, request: bytes = b"") -> socket.socket:
        """A client that takes in very little until it is read from."""
        client = socket.socket()
        client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        client.settimeout(WAIT)
        client.connect(("127.0.0.1", self.port))
        client.sendall(request)
        return client

    def get(self, path: str, extra: str = "") -> bytes:
        return f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n{extra}\r\n".encode("ascii")

    def websocket(self) -> socket.socket:
        key = base64.b64encode(os.urandom(16)).decode()
        upgrade = (
            f"Origin: http://127.0.0.1:8000\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Cookie: {self.cookie}\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
        )
        client = self.client(self.get("/api/ws", upgrade))
        answer = b""
        while b"\r\n\r\n" not in answer:
            answer += client.recv(1)
        assert answer.startswith(b"HTTP/1.1 101")
        return client

    @property
    def held(self) -> int:
        return len(self.uvicorn.server_state.connections)

    def wait_until_free(self) -> float:
        started = time.monotonic()
        while self.held:
            assert time.monotonic() - started < WAIT, f"{self.held} connections are still held"
            time.sleep(0.05)
        return time.monotonic() - started


@pytest.fixture(params=LOOPS)
def server(request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    web = tmp_path / "web"
    web.mkdir()
    (web / "big.bin").write_bytes(BIG)
    (web / "small.bin").write_bytes(SMALL)
    limits = LimitsConfig(send_seconds=SEND_SECONDS, header_seconds=2)
    monkeypatch.setattr(main.Connections, "limits", limits)
    # A small kernel buffer, so that what a client leaves unread stays where the server can see it.
    monkeypatch.setattr(main, "SEND_BUFFER", 4096, raising=False)
    app = create_app(settings_for(tmp_path, config=Config(limits=limits), web_dir=web), clock=FakeClock())
    config = uvicorn.Config(
        app, host="127.0.0.1", port=0, http=main.Connections, ws_max_size=1_048_576, access_log=False, log_config=None
    )
    running = uvicorn.Server(config)
    factory = LOOPS[request.param]
    thread = threading.Thread(target=lambda: asyncio.run(running.serve(), loop_factory=factory), daemon=True)
    thread.start()
    deadline = time.monotonic() + WAIT
    while not running.started:
        assert thread.is_alive() and time.monotonic() < deadline, "the server did not start"
        time.sleep(0.02)
    port = running.servers[0].sockets[0].getsockname()[1]
    yield Server(
        port, running, sign_in_to_server(tmp_path / "data", f"http://127.0.0.1:{port}", "http://127.0.0.1:8000")
    )
    running.should_exit = True
    running.force_exit = True
    thread.join(WAIT)


@pytest.mark.parametrize(
    ("path", "times"), [("/big.bin", 1), ("/big.bin", 50), ("/small.bin", 2)], ids=["one", "pipelined", "small"]
)
def test_an_unread_reply_is_cut_and_its_place_freed(server: Server, path: str, times: int) -> None:
    with server.client(server.get(path) * times):
        time.sleep(0.3)
        assert server.held == 1
        server.wait_until_free()


def test_an_unread_reply_is_cut_when_the_server_wants_to_close(server: Server) -> None:
    with server.client(server.get("/big.bin", "Connection: close\r\n")):
        time.sleep(0.3)
        server.wait_until_free()


def test_a_reader_that_stops_half_way_is_cut(server: Server) -> None:
    with server.client(server.get("/big.bin")) as client:
        taken = 0
        while taken < len(BIG) // 4:
            taken += len(client.recv(65536))
        server.wait_until_free()


def test_a_slow_steady_reader_gets_every_byte(server: Server) -> None:
    with server.client(server.get("/big.bin", "Connection: close\r\n")) as client:
        started = time.monotonic()
        received = bytearray()
        while piece := client.recv(16_384):  # to the end, which `Connection: close` brings
            received += piece
            time.sleep(0.025)  # about 650 KB/s
    assert time.monotonic() - started > 2.5 * SEND_SECONDS
    assert bytes(received).partition(b"\r\n\r\n")[2] == BIG


def test_an_idle_connection_that_has_read_its_reply_is_left_to_keep_alive(server: Server) -> None:
    with server.client(server.get("/small.bin")) as client:
        received = bytearray()
        while not received.endswith(SMALL):
            received += client.recv(65536)
        time.sleep(1.6 * SEND_SECONDS)
        client.sendall(server.get("/small.bin"))  # still open
        assert client.recv(15).startswith(b"HTTP/1.1 200")


# WebSocket. Every message below is answered with an error of about 100 bytes.


def frame(text: str) -> bytes:
    """A masked text frame, as a browser sends it (mask of zeros)."""
    data = text.encode()
    assert len(data) < 65536
    length = bytes([0x80 | len(data)]) if len(data) < 126 else bytes([0xFE]) + struct.pack("!H", len(data))
    return b"\x81" + length + bytes(4) + data


JUNK = frame(json.dumps({"type": "nonsense", "id": "i" * 60}))


def test_a_socket_that_is_never_read_is_cut_and_its_place_freed(server: Server) -> None:
    with server.websocket() as client:
        client.settimeout(1)
        with suppress(OSError):  # the server stops reading, then cuts
            for _ in range(200):
                client.sendall(JUNK * 100)
        server.wait_until_free()
    with server.websocket():  # the place is free again
        assert server.held == 1


def test_a_slow_steady_socket_reader_gets_every_answer(server: Server) -> None:
    count = 6000
    with server.websocket() as client:
        sender = threading.Thread(target=client.sendall, args=(JUNK * count,), daemon=True)
        sender.start()
        started = time.monotonic()
        received = bytearray()
        while received.count(b"Not a message.") < count:
            piece = client.recv(16_384)
            assert piece, f"cut after {received.count(b'Not a message.')} answers"
            received += piece
            time.sleep(0.05)
        sender.join(WAIT)
    assert time.monotonic() - started > 2 * SEND_SECONDS
