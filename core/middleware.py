"""Every check of contracts section 7, in one ASGI middleware, so no route can forget them."""

from __future__ import annotations

from contextlib import suppress
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core import auth
from core.config import Settings
from core.context import SafeLogger
from core.errors import error_response
from core.peers import default_gateway, is_local_peer

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
COOKIE = "jarvis_session"
OTHER_BODY_BYTES = 64 * 1024
EXEMPT = frozenset(
    {("GET", "/api/health"), ("GET", "/api/auth/status"), ("POST", "/api/auth/face"), ("POST", "/api/auth/pin")}
)
_READ_ONLY = ("GET", "HEAD")
_CLOSE_CODES = {"locked": 4401, "bad_origin": 4403}


def check_stub_origins(settings: Settings) -> None:
    """The stub lets everyone in, so it refuses to serve a site that is not on this machine."""
    if auth.IS_STUB and any(urlsplit(origin).hostname not in LOCAL_HOSTS for origin in settings.site_origins):
        raise RuntimeError(
            "JARVIS_SITE_ORIGIN names another machine, but there is no unlock yet. Use 127.0.0.1 or localhost."
        )


def _host_name(host: str) -> str | None:
    try:
        return urlsplit(f"//{host}").hostname
    except ValueError:
        return None


def _body_limit(content_type: str, settings: Settings) -> int:
    kind = content_type.split("/")[0].strip().lower()
    limits = settings.config.limits
    return {"audio": limits.clip_bytes, "image": limits.image_bytes}.get(kind, OTHER_BODY_BYTES)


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


class Checks:
    def __init__(self, app: ASGIApp, settings: Settings, log: SafeLogger) -> None:
        self.app = app
        self._settings = settings
        self._log = log
        origin_hosts = {urlsplit(origin).hostname for origin in settings.site_origins}
        self._hosts = LOCAL_HOSTS | origin_hosts
        self._gateway = default_gateway()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        started = False

        async def tracked(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            await self._check(scope, receive, tracked)
        except Exception as exc:  # caught here so the server never logs the message
            self._log.exception("unhandled_error", exc)
            with suppress(Exception):  # the connection may be gone already
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1011})
                elif not started:
                    await error_response("error", "Something went wrong.")(scope, receive, send)

    async def _refusal(self, scope: Scope, headers: Headers) -> tuple[str, str] | None:
        """(code, message) when the request may not pass. Puts the session on `scope["state"]`."""
        if _host_name(headers.get("host", "")) not in self._hosts:
            return "bad_origin", "Unknown host."
        peer = scope["client"][0] if scope.get("client") else None
        if auth.IS_STUB and not is_local_peer(peer, self._gateway):
            return "bad_origin", "Only this machine may connect until unlock exists."
        method = scope.get("method", "WEBSOCKET")
        if method not in _READ_ONLY and headers.get("origin") not in self._settings.site_origins:
            return "bad_origin", "Unknown origin."
        path = scope["path"]
        if (path == "/api" or path.startswith("/api/")) and (method, path) not in EXEMPT:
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
        path, method = scope["path"], scope["method"]
        if not scope["app"].state.ready and path.startswith("/api/") and path != "/api/health":
            await error_response("unavailable", "Jarvis is not ready.")(scope, receive, send)
            return
        read = await _read_body(receive, _body_limit(headers.get("content-type", ""), self._settings))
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

        await self.app(scope, replay, watch)
        session = scope.get("state", {}).get("session")
        if session is not None and method in ("POST", "PUT", "PATCH", "DELETE") and 200 <= status < 400:
            await auth.touch(session)
