"""The checks and routes of contracts section 7."""

from collections.abc import MutableMapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from starlette.types import ASGIApp, Receive, Scope, Send

from core import auth
from core.context import SafeLogger
from core.middleware import Checks
from tests.fakes.app import ORIGIN, running, say, settings_for


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "", "[", "localhost@evil.example"])
def test_unknown_host_is_refused(tmp_path: Path, host: str) -> None:
    with running(tmp_path) as client:
        assert client.get("/api/health", headers={"Host": host}).status_code == 403


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost", "LOCALHOST:8000"])
def test_local_hosts_pass(tmp_path: Path, host: str) -> None:
    with running(tmp_path) as client:
        assert client.get("/api/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("origin", [None, "null", "http://evil.example", "http://127.0.0.1:9000"])
def test_writing_needs_our_origin(tmp_path: Path, origin: str | None) -> None:
    with running(tmp_path) as client:
        del client.headers["Origin"]
        headers = {"Origin": origin} if origin else {}
        response = client.post("/api/command", json={"text": "note x"}, headers=headers)
        assert response.status_code == 403
        assert response.json() == {"error": {"code": "bad_origin", "message": "Unknown origin."}}
        assert client.get("/api/personalities").status_code == 200  # reading needs none


def test_a_session_is_needed_except_for_the_exempt_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def nobody(token: str | None) -> None:
        return None

    with running(tmp_path) as client:
        monkeypatch.setattr(auth, "authenticate", nobody)
        for method, path in [
            ("GET", "/api/personalities"),
            ("GET", "/api/skills/notes/items"),
            ("POST", "/api/command"),
            ("GET", "/api/no-such-route"),
        ]:
            response = client.request(method, path, json={})
            assert (response.status_code, response.json()["error"]["code"]) == (401, "locked"), path
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/auth/status").status_code == 200


def test_the_cookie_is_the_token_and_only_writes_that_succeed_touch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tokens: list[str | None] = []
    touched: list[auth.Session] = []

    async def authenticate(token: str | None) -> auth.Session:
        tokens.append(token)
        return auth.Session("s", None)

    async def touch(session: auth.Session) -> None:
        touched.append(session)

    monkeypatch.setattr(auth, "authenticate", authenticate)
    monkeypatch.setattr(auth, "touch", touch)
    with running(tmp_path) as client:
        client.cookies.set("jarvis_session", "token-1")
        client.get("/api/personalities")
        client.post("/api/command", json={"wrong": 1})
        client.post("/api/confirm", json={"id": "none", "answer": "yes"})
        assert touched == []
        say(client, "note x")
        assert [session.id for session in touched] == ["s"]
        assert set(tokens) == {"token-1"}


def test_auth_status(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        body = client.get("/api/auth/status").json()
    assert body == {"unlocked": True, "methods": ["pin"], "test_services": False, "clip_seconds": 30}


def test_auth_status_shows_a_test_service(tmp_path: Path) -> None:
    with running(tmp_path, env={"JARVIS_GOOGLE_BASE_URL": "http://mock:1"}) as client:
        assert client.get("/api/auth/status").json()["test_services"] is True


@pytest.mark.parametrize(
    ("content_type", "size"),
    [
        ("application/json", 64 * 1024 + 1),
        ("audio/webm", 5_242_881),
        ("image/jpeg", 2_097_153),
    ],
)
def test_large_bodies_are_refused(tmp_path: Path, content_type: str, size: int) -> None:
    with running(tmp_path) as client:
        response = client.post("/api/command", content=b"x" * size, headers={"Content-Type": content_type})
        assert (response.status_code, response.json()["error"]["code"]) == (413, "too_large")


def test_a_large_body_without_a_length_is_refused(tmp_path: Path) -> None:
    def chunks() -> Any:
        for _ in range(70):
            yield b"x" * 1024

    with running(tmp_path) as client:
        headers = {"Content-Type": "application/json"}
        assert client.post("/api/command", content=chunks(), headers=headers).status_code == 413


def test_long_text_is_refused(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert say(client, "note " + "a" * 1995)["status"] == "ok"
        response = client.post("/api/command", json={"text": "note " + "a" * 1996})
        assert response.status_code == 413


@pytest.mark.parametrize(
    "body", [b"", b"not json", b"[1]", b"{}", b'{"text": 5}', b'{"text": "x", "secret-marker": 1}']
)
def test_bad_requests_get_the_error_body_without_an_echo(tmp_path: Path, body: bytes) -> None:
    with running(tmp_path) as client:
        response = client.post("/api/command", content=body, headers={"Content-Type": "application/json"})
        assert response.status_code == 400
        assert response.json() == {"error": {"code": "bad_request", "message": "That request is not valid."}}


def test_command_result_shape(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert say(client, "Jarvis, note buy milk") == {
            "status": "ok",
            "reply": "Noted.",
            "personality": "jarvis",
            "action": "notes.add",
            "heard": "Jarvis, note buy milk",
            "suggestion": None,
            "confirm": None,
        }


def test_personality_routes(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        body = client.get("/api/personalities").json()
        assert body["active"] == "jarvis"
        assert body["items"] == [
            {"id": "jarvis", "name": "Jarvis", "theme": "blue", "voice_engine": "piper"},
            {"id": "yuki", "name": "Yuki", "theme": "pink", "voice_engine": "kokoro"},
        ]
        assert client.put("/api/personalities/active", json={"id": "yuki"}).json() == {"active": "yuki"}
        assert client.get("/api/personalities").json()["active"] == "yuki"
        assert client.put("/api/personalities/active", json={"id": "nobody"}).status_code == 404
        avatar = client.get("/api/personalities/yuki/avatar")
        assert avatar.headers["content-type"] == "image/png"
        assert avatar.content.startswith(b"\x89PNG")
        assert client.get("/api/personalities/nobody/avatar").status_code == 404


def test_the_active_personality_survives_a_restart(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        say(client, "Yuki")
    with running(tmp_path) as client:
        assert client.get("/api/personalities").json()["active"] == "yuki"


async def send_through_checks(
    tmp_path: Path,
    scope: dict[str, Any],
    incoming: list[dict[str, Any]],
    app: ASGIApp | None = None,
    *,
    signed_in: bool = True,
) -> tuple[list[dict[str, Any]], int]:
    """Call the middleware as a server does. Returns what it sent and how many messages it read."""
    sent: list[dict[str, Any]] = []
    read = 0

    async def receive() -> dict[str, Any]:
        nonlocal read
        read += 1
        return incoming[min(read, len(incoming)) - 1]

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(dict(message))

    async def unreachable(scope: Scope, receive: Receive, send: Send) -> None:
        raise AssertionError("the app must not be called")

    state = SimpleNamespace(state=SimpleNamespace(ready=True))
    base = {"client": ("127.0.0.1", 1), "headers": [(b"host", b"127.0.0.1")], "app": state, "query_string": b""}
    checks = Checks(app or unreachable, settings_for(tmp_path), SafeLogger())
    with pytest.MonkeyPatch.context() as patch:
        if signed_in:

            async def somebody(token: str | None) -> auth.Session:
                return auth.Session("s", None)

            async def touch(session: auth.Session) -> None:
                return None

            patch.setattr(auth, "authenticate", somebody)
            patch.setattr(auth, "touch", touch)
        await checks(base | scope, receive, send)
    return sent, read


def http_post() -> dict[str, Any]:
    return {
        "type": "http",
        "method": "POST",
        "path": "/api/command",
        "headers": [(b"host", b"127.0.0.1"), (b"origin", ORIGIN.encode())],
    }


async def test_a_body_is_counted_as_it_streams_in(tmp_path: Path) -> None:
    endless = {"type": "http.request", "body": b"x" * 1024, "more_body": True}
    sent, read = await send_through_checks(tmp_path, http_post(), [endless])
    assert sent[0]["status"] == 413
    assert read == 65  # stopped at the first kilobyte past 64 KiB


async def test_a_get_body_is_limited_too(tmp_path: Path) -> None:
    body = {"type": "http.request", "body": b"x" * (64 * 1024 + 1)}
    scope = {"type": "http", "method": "GET", "path": "/api/health"}
    sent, _ = await send_through_checks(tmp_path, scope, [body])
    assert sent[0]["status"] == 413


async def test_half_a_body_is_never_acted_on(tmp_path: Path) -> None:
    half = {"type": "http.request", "body": b'{"text"', "more_body": True}
    sent, _ = await send_through_checks(tmp_path, http_post(), [half, {"type": "http.disconnect"}])
    assert sent == []


@pytest.mark.parametrize("kind", ["http", "websocket"])
async def test_an_unhandled_error_is_not_raised_to_the_server(
    tmp_path: Path, kind: str, caplog: pytest.LogCaptureFixture
) -> None:
    async def crash(scope: Scope, receive: Receive, send: Send) -> None:
        raise RuntimeError("marker-crash")

    scope: dict[str, Any] = http_post() if kind == "http" else {"type": "websocket", "path": "/elsewhere"}
    scope["headers"] = [(b"host", b"127.0.0.1"), (b"origin", ORIGIN.encode())]
    sent, _ = await send_through_checks(tmp_path, scope, [{"type": "http.request"}], crash)
    if kind == "http":
        assert sent[0]["status"] == 500
        assert b'"code":"error"' in sent[1]["body"]
    else:
        assert sent == [{"type": "websocket.close", "code": 1011}]
    assert "marker-crash" not in caplog.text


@pytest.mark.parametrize(("origin", "code"), [("http://evil.example", 4403), (ORIGIN, 4401)])
async def test_a_refused_websocket_is_accepted_then_closed_and_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, origin: str, code: int
) -> None:
    async def nobody(token: str | None) -> None:
        return None

    monkeypatch.setattr(auth, "authenticate", nobody)
    scope = {"type": "websocket", "path": "/api/ws", "headers": [(b"host", b"127.0.0.1"), (b"origin", origin.encode())]}
    sent, read = await send_through_checks(tmp_path, scope, [{"type": "websocket.connect"}], signed_in=False)
    assert sent == [{"type": "websocket.accept"}, {"type": "websocket.close", "code": code}]
    assert read == 1  # only the connect event


@pytest.mark.parametrize("path", ["/" + "a" * 5000, "/%00", "/a/" + "b" * 300])
def test_a_path_the_file_system_refuses_is_not_found(tmp_path: Path, path: str) -> None:
    web = tmp_path / "web"
    web.mkdir()
    with running(tmp_path, web_dir=web) as client:
        assert client.get(path).status_code == 404
