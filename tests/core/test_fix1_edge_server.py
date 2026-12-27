"""The server as the image starts it: the Dockerfile's flags, with tiny limits (BS-25, BS-26, TF-02)."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import ClientConnection, connect
from websockets.typing import Origin

from core.config import ROOT
from tests.fakes.app import sign_in_to_server

START_SECONDS = 30
WAIT = 15  # far beyond any limit set here, so that a missing limit fails instead of hanging


def image_command() -> list[str]:
    last = (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()[-1]
    command: list[str] = json.loads(last.removeprefix("CMD "))
    return command


@dataclass(frozen=True)
class Server:
    port: int
    cookie: str = ""  # of a session made with the PIN

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def health(self, **headers: str) -> int:
        return httpx.get(f"{self.origin}/api/health", headers=headers, timeout=WAIT).status_code

    def post(self, text: str = "what time is it") -> httpx.Response:
        return httpx.post(
            f"{self.origin}/api/command",
            json={"text": text},
            headers={"Origin": self.origin, "Cookie": self.cookie},
            timeout=WAIT,
        )

    def raw(self, request: str) -> socket.socket:
        connection = socket.create_connection(("127.0.0.1", self.port), timeout=WAIT)
        connection.sendall(request.encode("ascii"))
        return connection

    def unfinished(self, length: int) -> socket.socket:
        """A request that promises `length` bytes of audio and never sends the last one.

        It returns once the server holds room for it: "100 Continue" is sent when the body is first read (TU-04).
        """
        connection = self.raw(
            f"POST /api/command HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: {self.origin}\r\nCookie: {self.cookie}\r\n"
            f"Content-Type: audio/webm\r\nContent-Length: {length}\r\nExpect: 100-continue\r\n\r\n"
        )
        interim = b""
        while not interim.endswith(b"\r\n\r\n"):
            piece = connection.recv(1)
            assert piece, interim
            interim += piece
        assert interim.startswith(b"HTTP/1.1 100"), interim
        connection.sendall(b"x" * (length - 1))
        return connection

    def websocket(self) -> ClientConnection:
        url = f"ws://127.0.0.1:{self.port}/api/ws"
        return connect(url, origin=Origin(self.origin), additional_headers={"Cookie": self.cookie}, open_timeout=WAIT)


def read_all(connection: socket.socket) -> bytes:
    """Everything until the server closes. Raises TimeoutError when it never does."""
    received = b""
    with suppress(ConnectionResetError, ConnectionAbortedError):
        while piece := connection.recv(65536):
            received += piece
    return received


@pytest.fixture
def serve(tmp_path: Path) -> Iterator[Callable[..., Server]]:
    processes: list[subprocess.Popen[bytes]] = []

    def start(limits: dict[str, float] | None = None, **env: str) -> Server:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        config = tmp_path / "jarvis.yaml"
        config.write_text(json.dumps({"limits": limits or {}}), encoding="utf-8")
        command = image_command()[1:]
        command[command.index("--host") + 1] = "127.0.0.1"
        command[command.index("--port") + 1] = str(port)
        log_file = tmp_path / "server.log"
        log = log_file.open("w")
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", *command],
            cwd=ROOT,
            env=os.environ
            | {
                "JARVIS_DATA_DIR": str(tmp_path / "data"),
                "JARVIS_CONFIG": str(config),
                "JARVIS_SITE_ORIGIN": f"http://127.0.0.1:{port}",
            }
            | env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        processes.append(process)
        log.close()
        server = Server(port)
        deadline = time.monotonic() + START_SECONDS
        while process.poll() is None and time.monotonic() < deadline:  # it logs no "running on" line
            with suppress(httpx.TransportError):
                server.health()
                return Server(port, sign_in_to_server(tmp_path / "data", server.origin))
        pytest.fail(f"the server did not start: {log_file.read_text(encoding='utf-8')}")

    yield start
    for process in processes:
        process.kill()
        process.wait(timeout=WAIT)


def test_forwarded_headers_never_change_the_peer(serve: Callable[..., Server]) -> None:
    """BS-26. Trusted, the header would turn this peer into a stranger (and a stranger into loopback)."""
    server = serve(FORWARDED_ALLOW_IPS="*")
    assert server.health(**{"X-Forwarded-For": "8.8.8.8"}) == 200


def test_a_request_that_never_completes_its_headers_is_closed(serve: Callable[..., Server]) -> None:
    server = serve({"header_seconds": 0.3})
    with server.raw("GET /api/health HTTP/1.1\r\nHost: 127") as half, server.raw("") as silent:
        assert read_all(half) == b""
        assert read_all(silent) == b""
    # The same for a second request on a connection that has already been answered.
    with server.raw("GET /api/health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n") as kept:
        assert kept.recv(65536).startswith(b"HTTP/1.1 200")
        kept.sendall(b"GET /api/he")
        read_all(kept)
    assert server.health() == 200


def test_a_body_that_stalls_is_refused_and_its_room_freed(serve: Callable[..., Server]) -> None:
    # The window has to outlast one request from here, which on a busy machine can take more than a second (TU-04).
    server = serve({"body_seconds": 4, "open_body_bytes": 70_000, "clip_bytes": 70_000, "image_bytes": 1000})
    with server.unfinished(69_990) as held:
        # The room is taken: another body is turned away, but the health check, which has none, still answers.
        # Headers alone: the refusal closes the connection, and on Windows a body still on its way then resets it
        # before the answer is read.
        with server.raw(
            f"POST /api/command HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: {server.origin}\r\nCookie: {server.cookie}\r\n"
            "Content-Type: application/json\r\nContent-Length: 30\r\n\r\n"
        ) as turned_away:
            assert read_all(turned_away).startswith(b"HTTP/1.1 503")
        assert server.health() == 200
        answer = read_all(held)
    assert answer.startswith(b"HTTP/1.1 400"), answer[:100]
    assert b"too long to arrive" in answer
    assert server.post().status_code == 200


@pytest.mark.parametrize("pieces", [1, 4])
def test_a_frame_over_the_limit_closes_the_socket(serve: Callable[..., Server], pieces: int) -> None:
    server = serve()
    size = 1_200_000 // pieces
    with server.websocket() as page:
        with suppress(ConnectionClosed):
            page.send([b"x" * size] * pieces)
        with pytest.raises(ConnectionClosed) as closed:
            while True:
                page.recv(timeout=WAIT)
    assert closed.value.rcvd and closed.value.rcvd.code == 1009


def test_a_very_long_command_is_answered_with_its_id(serve: Callable[..., Server]) -> None:
    """TF-02."""
    server = serve()
    with server.websocket() as page:
        page.send(json.dumps({"type": "text", "id": "c1", "text": "a" * 100_000}))
        answer = json.loads(page.recv(timeout=WAIT))
    assert (answer["type"], answer["id"], answer["code"]) == ("error", "c1", "too_large")
