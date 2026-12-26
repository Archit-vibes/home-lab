"""The checks and routes of contracts section 7."""

from pathlib import Path
from typing import Any

import pytest

from core import auth
from tests.fakes.app import running, say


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
    assert body == {"unlocked": True, "methods": ["face", "pin"], "test_services": False}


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
