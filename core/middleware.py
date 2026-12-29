"""Every check of contracts section 7, in one ASGI middleware, so no route can forget them."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core import auth
from core.auth.sessions import COOKIE as COOKIE  # also used by the socket
from core.config import OTHER_BODY_BYTES, Settings
from core.context import SafeLogger
from core.errors import error_response

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
EXEMPT = frozenset(
    {
        ("GET", "/api/health"),
        ("GET", "/api/auth/status"),
        ("POST", "/api/auth/face"),
        ("POST", "/api/auth/pin"),
        # A redirect back from another site, which a SameSite=Strict cookie never follows. The route acts only on a
        # single-use state that an unlocked session made (D-079).
        ("GET", "/api/skills/google/callback"),
        ("WEBSOCKET", "/api/notices/ws"),  # checks for itself who may get what (D-080)
    }
)
# What a request without a session may send. Only a face photo is larger, and those are counted apart, so that
# headers alone can never take the room of other requests (contracts section 14).
UNLOCK_BODY_BYTES = 1024
_FACE = ("POST", "/api/auth/face")
_READ_ONLY = ("GET", "HEAD")
# The requests that carry a typed text or a tap, and the answers that mean the server would not take it. A tap on an
# unknown question is a 404 and is not one of them (contracts section 6).
_INPUTS = frozenset({("POST", "/api/command"), ("POST", "/api/confirm")})
_REFUSED = frozenset({400, 413, 503})
_CLOSE_CODES = {"locked": 4401, "bad_origin": 4403}
_NO_FRAMING = {"X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'"}


def _host_name(host: str) -> str | None:
    try:
        return urlsplit(f"//{host}").hostname
    except ValueError:
        return None


def _body_limit(content_type: str, settings: Settings) -> int:
    kind = content_type.split("/")[0].strip().lower()
    limits = settings.config.limits
    return {"audio": limits.clip_bytes, "image": limits.image_bytes}.get(kind, OTHER_BODY_BYTES)


def _is_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def _declared_size(headers: Headers, limit: int) -> int:
    """The room a body may need, before any of it is read: 0 for none, `limit` when its length is not said."""
    if "transfer-encoding" in headers:
        return limit
    length = headers.get("content-length", "0")
    return min(int(length), limit) if length.isdecimal() else limit


async def _refuse_and_close(code: str, message: str, scope: Scope, receive: Receive, send: Send) -> None:
    """For a body that will not be read: closing frees the connection at once."""
    response = error_response(code, message)
    response.headers["Connection"] = "close"
    await response(scope, receive, send)


async def _read_body(receive: Receive, limit: int) -> tuple[bytes, bool] | None:
    """(body, too_large), counted as it arrives. None when the client left before the end."""
    body = bytearray()
    while True:
        message = await receive()
        if message["type"] != "http.request":
            return None
        body += message.get("body", b"")
        if len(body) > limit:
            return b"", True
        if not message.get("more_body"):
            return bytes(body), False


def _cancelling(scope: Scope, send: Send) -> Send:
    """`send` that drops the session's pending question before a refusal of its input goes out."""

    async def watched(message: Message) -> None:
        if message["type"] == "http.response.start" and message["status"] in _REFUSED:
            pipeline = getattr(scope["app"].state, "pipeline", None)
            if pipeline:
                await pipeline.refuse(scope["state"]["session"])
        await send(message)

    return watched


class Checks:
    def __init__(self, app: ASGIApp, settings: Settings, log: SafeLogger) -> None:
        self.app = app
        self._settings = settings
        self._log = log
        origin_hosts = {urlsplit(origin).hostname for origin in settings.site_origins}
        self._hosts = LOCAL_HOSTS | origin_hosts
        self._held = 0  # bytes of declared bodies being read or handled, for requests with a session
        self._face_held = 0  # the same for face unlock, which needs none

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        started = False

        async def tracked(message: Message) -> None:
            nonlocal started
            started = True
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(_NO_FRAMING)
                # Nothing from the API is stored. The page's files may be, but are asked for again each time.
                headers["Cache-Control"] = "no-store" if _is_api(scope["path"]) else "no-cache"
            await send(message)

        try:
            await self._check(scope, receive, tracked)
        except Exception as exc:  # caught here so the server never logs the message
            self._log.exception("unhandled_error", exc)
            with suppress(Exception):  # the connection may be gone already
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1011})
                elif not started:
                    await error_response("error", "Something went wrong.")(scope, receive, tracked)

    async def _refusal(self, scope: Scope, headers: Headers) -> tuple[str, str] | None:
        """(code, message) when the request may not pass. Puts the session on `scope["state"]`."""
        if _host_name(headers.get("host", "")) not in self._hosts:
            return "bad_origin", "Unknown host."
        method = scope.get("method", "WEBSOCKET")
        if method not in _READ_ONLY and headers.get("origin") not in self._settings.site_origins:
            return "bad_origin", "Unknown origin."
        path = scope["path"]
        if not scope["app"].state.ready and _is_api(path):
            return None  # no session can be checked yet: HTTP answers 503 below, the socket route closes 1011
        if _is_api(path) and (method, path) not in EXEMPT:
            session = await auth.authenticate(HTTPConnection(scope).cookies.get(COOKIE))
            if session is None:
                return "locked", "Unlock first."
            scope.setdefault("state", {})["session"] = session
        return None

    async def _check(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = Headers(scope=scope)
        refusal = await self._refusal(scope, headers)
        if scope["type"] == "websocket":
            if refusal is None:
                await self.app(scope, receive, send)
                return
            # Accepted and then closed: a browser only sees the close code of an open socket.
            await receive()
            await send({"type": "websocket.accept"})
            await send({"type": "websocket.close", "code": _CLOSE_CODES[refusal[0]]})
            return
        if refusal:
            await error_response(*refusal)(scope, receive, send)
            return
        path = scope["path"]
        if not scope["app"].state.ready and _is_api(path) and path != "/api/health":
            await error_response("unavailable", "Jarvis is not ready.")(scope, receive, send)
            return
        if (scope["method"], path) in _INPUTS:
            send = _cancelling(scope, send)
        limits = self._settings.config.limits
        content_type = headers.get("content-type", "")
        limit = _body_limit(content_type, self._settings)
        session = scope.get("state", {}).get("session")
        face = False
        if session is None:
            face = (scope["method"], path) == _FACE and content_type.split("/")[0].strip().lower() == "image"
            limit = limits.image_bytes if face else UNLOCK_BODY_BYTES
        size = _declared_size(headers, limit) if session is not None or face else 0
        held = self._face_held if face else self._held
        room = 2 * limits.image_bytes if face else limits.open_body_bytes
        if size and held + size > room:
            await _refuse_and_close("unavailable", "Jarvis is busy. Try again.", scope, receive, send)
            return
        self._count(face, size)
        try:
            await self._handle(scope, receive, send, limit)
        finally:
            self._count(face, -size)

    def _count(self, face: bool, size: int) -> None:
        if face:
            self._face_held += size
        else:
            self._held += size

    async def _handle(self, scope: Scope, receive: Receive, send: Send, limit: int) -> None:
        """Read the body, within its size and time, and give it to the app."""
        try:
            async with asyncio.timeout(self._settings.config.limits.body_seconds):
                read = await _read_body(receive, limit)
        except TimeoutError:
            await _refuse_and_close("bad_request", "That took too long to arrive.", scope, receive, send)
            return
        if read is None:
            return
        body, too_large = read
        if too_large:
            await error_response("too_large", "That is too large.")(scope, receive, send)
            return
        replayed = False
        status = 0

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def watch(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        method = scope["method"]
        await self.app(scope, replay, watch)
        session = scope.get("state", {}).get("session")
        if session is not None and method in ("POST", "PUT", "PATCH", "DELETE") and 200 <= status < 400:
            await auth.touch(session)
