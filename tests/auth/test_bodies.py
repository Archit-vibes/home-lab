"""Headers alone cannot take the room of other requests' bodies (contracts section 14, wave 1 bug-security note)."""

from __future__ import annotations

import asyncio
from collections.abc import MutableMapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from starlette.types import Receive, Scope, Send

from core import auth
from core.context import SafeLogger
from core.middleware import Checks
from tests.fakes.app import ORIGIN, settings_for


class Server:
    """The middleware alone, with an app that answers 200 and requests whose bodies are held back."""

    def __init__(self, tmp_path: Path) -> None:
        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            await receive()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        self.checks = Checks(app, settings_for(tmp_path), SafeLogger())
        self.go = asyncio.Event()

    def request(
        self, path: str, content_type: str, length: int, *, cookie: bool = False, method: str = "POST"
    ) -> asyncio.Task[int]:
        async def run() -> int:
            sent: list[MutableMapping[str, Any]] = []
            headers = [
                (b"host", b"127.0.0.1"),
                (b"origin", ORIGIN.encode()),
                (b"content-type", content_type.encode()),
                (b"content-length", str(length).encode()),
            ]
            if cookie:
                headers.append((b"cookie", b"jarvis_session=t"))
            scope = {"type": "http", "method": method, "path": path, "headers": headers, "client": ("127.0.0.1", 1)}
            scope["app"] = SimpleNamespace(state=SimpleNamespace(ready=True, pipeline=None))

            async def receive() -> dict[str, Any]:
                await self.go.wait()
                return {"type": "http.request", "body": b"x"}

            async def send(message: MutableMapping[str, Any]) -> None:
                sent.append(message)

            await self.checks(scope, receive, send)
            return int(sent[0]["status"])

        return asyncio.create_task(run())


@pytest.fixture(autouse=True)
def sessions(monkeypatch: pytest.MonkeyPatch) -> None:
    async def authenticate(token: str | None) -> auth.Session | None:
        return auth.Session("s", None) if token else None

    async def touch(session: auth.Session) -> None:
        return None

    monkeypatch.setattr(auth, "authenticate", authenticate)
    monkeypatch.setattr(auth, "touch", touch)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/auth/pin"),
        ("GET", "/api/auth/status"),
        ("GET", "/api/health"),
        ("POST", "/index.html"),
        ("GET", "/"),
    ],
)
async def test_what_needs_no_session_takes_no_room(tmp_path: Path, method: str, path: str) -> None:
    server = Server(tmp_path)
    waiting = [server.request(path, "audio/webm", 5_242_880, method=method) for _ in range(20)]
    await asyncio.sleep(0)
    assert (server.checks._held, server.checks._face_held) == (0, 0)
    command = server.request("/api/command", "audio/webm", 5_242_880, cookie=True)
    server.go.set()
    assert await command == 200
    await asyncio.gather(*waiting)


async def test_face_uploads_have_a_small_room_of_their_own(tmp_path: Path) -> None:
    server = Server(tmp_path)
    size = 2_097_152
    held = [server.request("/api/auth/face", "image/jpeg", size) for _ in range(2)]
    await asyncio.sleep(0)
    assert await server.request("/api/auth/face", "image/jpeg", size) == 503
    others = [
        server.request("/api/auth/pin", "application/json", 30),
        server.request("/api/command", "audio/webm", 5_242_880, cookie=True),
    ]
    await asyncio.sleep(0)
    assert server.checks._held == 5_242_880
    server.go.set()
    assert await asyncio.gather(*held, *others) == [200] * 4
    assert (server.checks._held, server.checks._face_held) == (0, 0)


async def test_a_pin_body_over_a_kilobyte_is_refused(tmp_path: Path) -> None:
    server = Server(tmp_path)
    task = server.request("/api/auth/pin", "application/json", 2000)
    checks = server.checks

    async def big(scope: Scope, receive: Receive, send: Send) -> None:
        raise AssertionError("not reached")

    checks.app = big
    server.go = asyncio.Event()
    task.cancel()

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"x" * 1025}

    sent: list[MutableMapping[str, Any]] = []

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    scope: Scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/auth/pin",
        "headers": [(b"host", b"127.0.0.1"), (b"origin", ORIGIN.encode())],
        "app": SimpleNamespace(state=SimpleNamespace(ready=True)),
    }
    await checks(scope, receive, send)
    assert sent[0]["status"] == 413
