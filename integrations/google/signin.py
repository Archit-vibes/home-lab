"""Sign in to Google once: `python -m integrations.google.signin`.

The installed-app flow with PKCE and a loopback redirect (docs/google-setup.md): open the printed address in a
browser on this machine, agree, and Google sends the browser back to the listener started here.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import secrets
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from core.config import Settings, load_settings
from core.context import Clock, HttpClient
from integrations.google import tokens
from integrations.google.client import (
    AUTH_URL,
    BASE_URL_NAME,
    Google,
    GoogleError,
    SignInFailed,
    google_url,
    in_container,
)

PORT = 8765
WAIT_SECONDS = 600.0
SCOPES = (
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.metadata",
)


class _Listener(ThreadingHTTPServer):
    """A thread for each connection: one that sends nothing, or a byte at a time, holds up neither the real callback
    nor the time limit."""

    daemon_threads = True
    block_on_close = False
    allow_reuse_address = os.name != "nt"  # on Windows this would let a second program take the port

    def __init__(self, address: tuple[str, int], state: str) -> None:
        self.state = state
        self.answer: dict[str, str] | None = None  # the first one; later ones change nothing
        self._first = threading.Lock()
        super().__init__(address, _Callback)

    def take(self, answer: dict[str, str]) -> None:
        with self._first:
            self.answer = self.answer or answer

    def handle_error(self, request: object, client_address: object) -> None:
        pass  # a browser that hangs up: nothing to report, and the default prints the request


class _Callback(BaseHTTPRequestHandler):
    server: _Listener
    timeout = 30

    def do_GET(self) -> None:
        query = {key: values[0] for key, values in parse_qs(urlsplit(self.path).query).items()}
        ours = secrets.compare_digest(query.get("state", "").encode(), self.server.state.encode())
        if not ours or not (query.get("code") or query.get("error")):
            self._page(404, "Nothing here.")
            return
        try:  # the page first: the command may end as soon as it has the answer
            self._page(200, "Google has answered. Look at the terminal for the result, then close this tab.")
        finally:
            self.server.take(query)

    def _page(self, status: int, text: str) -> None:
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass  # the request line holds the one-time code


def _wait(listener: _Listener, seconds: float, stop: threading.Event) -> dict[str, str]:
    deadline = time.monotonic() + seconds
    listener.timeout = 0.2
    while listener.answer is None:
        if stop.is_set() or time.monotonic() > deadline:
            raise SignInFailed("No answer came back in time. Nothing was saved.")
        listener.handle_request()
    return listener.answer


async def sign_in(
    settings: Settings,
    show: Callable[[str], None],
    *,
    port: int = PORT,
    wait_seconds: float = WAIT_SECONDS,
) -> None:
    """Listen, have `show` present the address, exchange the code and write the token file."""
    for name in ("JARVIS_GOOGLE_CLIENT_ID", "JARVIS_GOOGLE_CLIENT_SECRET"):
        if not settings.secret(name):
            raise SignInFailed(f"{name} is not set. Put it in .env first.")
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)  # 86 characters: within the 43 to 128 that PKCE asks for
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    # Every interface only inside a container, where the port is published on 127.0.0.1 alone (BS-08).
    host = "0.0.0.0" if in_container() else "127.0.0.1"
    try:
        listener = _Listener((host, port), state)
    except OSError as exc:
        raise SignInFailed(f"Port {port} is in use. Stop what holds it and try again.") from exc
    with listener:
        redirect = f"http://127.0.0.1:{listener.server_address[1]}"
        query = {
            "client_id": settings.secret("JARVIS_GOOGLE_CLIENT_ID"),
            "redirect_uri": redirect,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        show(f"{google_url(settings, AUTH_URL)}?{urlencode(query)}")
        stop = threading.Event()
        try:
            answer = await asyncio.to_thread(_wait, listener, wait_seconds, stop)
        finally:
            stop.set()  # after Ctrl-C the waiting thread must end too, or the command hangs
    if "error" in answer:
        raise SignInFailed("Google did not grant access. Nothing was saved.")

    http = HttpClient(settings.config.outbound_timeout_s)
    clock = Clock(settings.config.timezone)
    try:
        body = await Google(http, settings, clock).token_request(
            grant_type="authorization_code", code=answer["code"], code_verifier=verifier, redirect_uri=redirect
        )
    finally:
        await http.close()
    granted = body.get("scope")
    scopes = set(granted.split()) if isinstance(granted, str) else set()
    if not set(SCOPES) <= scopes:
        raise SignInFailed("Both calendar and mail access are needed. Nothing was saved; sign in again and allow both.")
    if scopes != set(SCOPES):
        raise SignInFailed(
            "Google granted more than the two permissions Jarvis asks for. Nothing was saved; "
            "remove Jarvis's access in your Google Account and sign in again."
        )
    if not body.get("refresh_token"):
        raise SignInFailed("Google gave no refresh token. Nothing was saved.")
    saved = tokens.Tokens(
        body["access_token"], body["refresh_token"], tokens.expiry(clock.utcnow(), body["expires_in"])
    )
    try:
        tokens.save(settings.data_dir, saved)
    except OSError as exc:
        raise SignInFailed("I couldn't save the sign-in in the data folder.") from exc


def _show(url: str) -> None:
    print(f"Open this address in a browser on this computer:\n\n{url}\n\nWaiting for Google's answer...", flush=True)


def main(show: Callable[[str], None] = _show) -> int:
    settings = load_settings()
    if settings.secret(BASE_URL_NAME):
        print("Using a test service, not Google.")
    try:
        asyncio.run(sign_in(settings, show))
    except GoogleError as exc:
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped. Nothing was saved.", file=sys.stderr)
        return 130
    print("Signed in to Google.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
