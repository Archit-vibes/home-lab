"""BS-37 and BS-36 with real sockets: pings from a client that never reads, and a reply taken slowly."""

from __future__ import annotations

import socket
import sys
import time
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path

import pytest

from core import main
from core.app import create_app
from core.config import Config, LimitsConfig
from tests.fakes.app import FakeClock, settings_for, sign_in_to_server
from tests.fakes.server import WAIT, Served, serve

BACKLOG = 65_536
PINGS = (b"\x89\xfd" + bytes(4) + b"p" * 125) * 500  # masked with zeros, 125 bytes each
SEND_SECONDS = 1.0


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Served]:
    web = tmp_path / "web"
    web.mkdir()
    (web / "big.bin").write_bytes(bytes(range(256)) * 24_576)  # 6 MiB, written in one piece
    limits = LimitsConfig(send_seconds=SEND_SECONDS)
    monkeypatch.setattr(main.Connections, "limits", limits)
    monkeypatch.setattr(main, "SOCKET_BACKLOG", BACKLOG)
    with serve(create_app(settings_for(tmp_path, config=Config(limits=limits), web_dir=web), clock=FakeClock())) as s:
        yield s


def connect(served: Served) -> socket.socket:
    client = socket.socket()
    client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    client.settimeout(WAIT)
    client.connect(("127.0.0.1", served.port))
    return client


def websocket(served: Served, data: Path) -> socket.socket:
    cookie = sign_in_to_server(data, f"http://127.0.0.1:{served.port}", "http://127.0.0.1:8000")
    client = connect(served)
    client.sendall(
        (
            "GET /api/ws HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: http://127.0.0.1:8000\r\n"
            f"Cookie: {cookie}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            "Sec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
    )
    answer = b""
    while b"\r\n\r\n" not in answer:
        answer += client.recv(1)
    assert answer.startswith(b"HTTP/1.1 101")
    return client


def test_pings_that_are_never_read_cut_the_socket(served: Served, tmp_path: Path) -> None:
    """Long before the send deadline could: the client must not be able to fill memory in that time."""
    main.Connections.limits = LimitsConfig(send_seconds=600)
    with websocket(served, tmp_path / "data") as client:
        sent, started = 0, time.monotonic()
        with suppress(ConnectionError):
            while time.monotonic() - started < WAIT:
                client.sendall(PINGS)
                sent += len(PINGS)
        assert time.monotonic() - started < WAIT, "the socket was not cut"
    assert sent < 40_000_000


def test_pings_that_are_read_are_all_answered(served: Served, tmp_path: Path) -> None:
    pong = b"\x8a\x7d" + b"p" * 125
    with websocket(served, tmp_path / "data") as client:
        for _ in range(8):  # 4000 pings, many times the backlog limit in total
            client.sendall(PINGS)
            answers = b""
            while len(answers) < 500 * len(pong):
                piece = client.recv(65_536)
                assert piece, "cut"
                answers += piece
            assert answers == pong * 500


def test_a_large_reply_is_not_taken_for_a_backlog(served: Served) -> None:
    with connect(served) as client:
        client.sendall(b"GET /big.bin HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        received = bytearray()
        while piece := client.recv(262_144):
            received += piece
    assert len(received.partition(b"\r\n\r\n")[2]) == 6 * 1024 * 1024


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux says what the kernel still holds (BS-36)")
def test_a_reader_slower_than_the_kernels_steps_is_not_cut(served: Served) -> None:
    """With the image's own send buffer, the kernel takes more from us less often than `send_seconds`."""
    with connect(served) as client:
        client.sendall(b"GET /big.bin HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        started, got = time.monotonic(), 0
        while time.monotonic() - started < 8 * SEND_SECONDS:
            got += len(client.recv(4096))
            # Asked of the server: after a cut the client still reads what the kernel holds, for many seconds.
            assert served.uvicorn.server_state.connections, f"cut after {got} bytes"
            time.sleep(0.1)  # about 40 KB/s: a step of the kernel's (some 170 KB) takes over 4 s
