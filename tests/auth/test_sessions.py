"""Sessions are checked on the server for every action and on open sockets (R-068, R-070, R-192, D-049)."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core.config import Config, SessionConfig
from tests.auth.conftest import App
from tests.auth.helpers import code, pin_try
from tests.fakes.app import ORIGIN, query, sign_in

SOCKET = {"Origin": ORIGIN, "Host": "127.0.0.1:8000"}
EXEMPT = {("GET", "/api/health"), ("GET", "/api/auth/status"), ("POST", "/api/auth/face"), ("POST", "/api/auth/pin")}
EXEMPT |= {("GET", "/api/skills/google/callback")}  # a single-use state guards it (tests/google)


def routes(client: TestClient) -> list[tuple[str, str]]:
    """Every HTTP route of the app, also those inside included routers."""

    def walk(items: Any, prefix: str) -> list[tuple[str, str]]:
        found: list[tuple[str, str]] = []
        for item in items:
            if isinstance(item, APIRoute):
                found += [(method, prefix + item.path) for method in item.methods or ()]
            elif router := getattr(item, "original_router", None):
                found += walk(router.routes, prefix + item.include_context.prefix)
            elif not isinstance(item, APIWebSocketRoute):
                found += walk(getattr(item, "routes", []), prefix)
        return found

    return walk(client.app.routes, "")  # type: ignore[attr-defined]


@pytest.mark.parametrize("cookie", [None, "made-up", "expired"])
def test_every_route_and_the_socket_need_a_live_session(jarvis: App, client: TestClient, cookie: str | None) -> None:
    if cookie == "expired":
        pin_try(client)
        jarvis.clock.advance(20 * 60 + 1)
    elif cookie:
        client.cookies.set("jarvis_session", cookie)
    found = routes(client)
    assert {("POST", "/api/command"), ("POST", "/api/enroll"), ("POST", "/api/auth/lock")} <= set(found)
    assert ("GET", "/api/skills/notes/items") in found
    before = query(client, "SELECT * FROM history")
    for method, path in set(found) - EXEMPT:
        response = client.request(method, path.replace("{id}", "1"), json={})
        assert code(response) == (401, "locked"), (method, path)
    with client.websocket_connect("/api/ws", headers=SOCKET) as socket, pytest.raises(WebSocketDisconnect) as closed:
        socket.receive_json()
    assert closed.value.code == 4401
    assert query(client, "SELECT * FROM history") == before


@pytest.mark.parametrize(
    "message",
    [
        {"type": "text", "id": "c1", "text": "note x"},
        {"type": "confirm", "id": "c1", "confirm_id": "x", "answer": "yes"},
        {"type": "clip.start", "id": "c1", "mime": "audio/webm", "source": "phone"},
        {"type": "clip.end", "id": "c1"},
        {"type": "clip.cancel", "id": "c1"},
        {"type": "ping"},
    ],
    ids=lambda message: str(message["type"]),
)
def test_an_open_socket_is_locked_by_the_next_message(jarvis: App, client: TestClient, message: dict[str, str]) -> None:
    sign_in(client)  # the cookie the socket's test address gets too
    with client.websocket_connect("/api/ws", headers=SOCKET) as socket:
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
        assert client.post("/api/auth/lock").json() == {"unlocked": False}
        socket.send_json(message)
        assert socket.receive_json() == {"type": "locked"}
    assert query(client, "SELECT * FROM notes") == []


def test_the_cookie_and_what_is_stored(client: TestClient) -> None:
    response = pin_try(client)
    header = response.headers["set-cookie"]
    token = response.cookies["jarvis_session"]
    for part in ("HttpOnly", "Max-Age=86400", "Path=/", "SameSite=strict"):
        assert part in header
    assert "Secure" not in header
    stored = query(client, "SELECT * FROM sessions")
    assert [row["id"] for row in stored] == [hashlib.sha256(token.encode()).hexdigest()]
    assert token not in str(stored)
    assert len(token) >= 43  # 32 random bytes


def test_the_cookie_is_secure_over_https(jarvis: App) -> None:
    from core.auth import pin

    pin.store(jarvis.tmp_path / "data", "246810", 6)
    origin = "https://jarvis.example.test"
    with jarvis.start(site_origins=(origin,)) as client:
        response = client.post("/api/auth/pin", json={"pin": "246810"}, headers={"Origin": origin})
        assert "Secure" in response.headers["set-cookie"]


def test_it_ends_after_twenty_idle_minutes_and_a_command_restarts_them(jarvis: App, client: TestClient) -> None:
    """R-070."""
    pin_try(client)
    jarvis.clock.advance(19 * 60 + 59)
    assert client.post("/api/command", json={"text": "note x"}).status_code == 200
    jarvis.clock.advance(20 * 60 - 1)
    assert client.get("/api/personalities").status_code == 200
    jarvis.clock.advance(1)
    assert code(client.post("/api/command", json={"text": "note y"})) == (401, "locked")


def test_reading_does_not_keep_it_alive(jarvis: App, client: TestClient) -> None:
    """R-071, R-192."""
    pin_try(client)
    for _ in range(4):
        jarvis.clock.advance(5 * 60)
        client.get("/api/personalities")
        client.get("/api/auth/status")
    assert client.get("/api/auth/status").json()["unlocked"] is False


def test_it_survives_a_restart_and_lock_now_ends_it(jarvis: App) -> None:
    from core.auth import pin

    pin.store(jarvis.tmp_path / "data", "246810", 6)
    with jarvis.start() as client:
        token = pin_try(client).cookies["jarvis_session"]
    with jarvis.start() as client:
        client.cookies.set("jarvis_session", token)
        assert client.get("/api/auth/status").json()["unlocked"] is True
        response = client.post("/api/auth/lock")
        assert 'jarvis_session=""' in response.headers["set-cookie"]
        client.cookies.set("jarvis_session", token)  # a copy of the cookie is no use afterwards
        assert code(client.get("/api/personalities")) == (401, "locked")


def test_the_idle_time_is_the_configured_one(jarvis: App) -> None:
    with jarvis.start(signed_in=True, config=Config(session=SessionConfig(idle_minutes=1))) as client:
        jarvis.clock.advance(61)
        assert code(client.get("/api/personalities")) == (401, "locked")


def test_status(jarvis: App) -> None:
    with jarvis.start() as client:
        assert client.get("/api/auth/status").json() == {
            "unlocked": False,
            "methods": [],
            "test_services": False,
            "clip_seconds": 30,
        }


def test_status_says_the_configured_clip_length_and_reload_rule(jarvis: App) -> None:
    """AC-04."""
    config = Config.model_validate({"limits": {"clip_seconds": 12}, "session": {"ask_face_on_reload": True}})
    with jarvis.start(signed_in=True, config=config) as client:
        body = client.get("/api/auth/status").json()
    assert (body["clip_seconds"], body["reauth_on_load"], body["methods"]) == (12, True, ["pin"])
