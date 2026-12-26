"""Build the app for a test: its own data folder, a local client and, if wanted, a fixed time."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from core.app import create_app
from core.auth import Session, pin
from core.auth.sessions import COOKIE, session_id
from core.config import ROOT, Config, SessionConfig, Settings, load_settings
from core.context import Clock

ORIGIN = "http://127.0.0.1:8000"
PIN = "246810"
# Longer than any test's clock is moved on, unless the test brings its own session settings.
IDLE_MINUTES = 60 * 24 * 1000
WAVE_1_SKILLS = ("clock", "notes")
# A Friday, 10:00 in Asia/Kolkata.
FRIDAY = datetime(2027, 1, 1, 4, 30, tzinfo=UTC)


class FakeClock(Clock):
    def __init__(self, moment: datetime = FRIDAY, timezone: str = "Asia/Kolkata") -> None:
        super().__init__(timezone)
        self.moment = moment

    def utcnow(self) -> datetime:
        return self.moment

    def advance(self, seconds: float) -> None:
        self.moment += timedelta(seconds=seconds)


def settings_for(tmp_path: Path, config: Config | None = None, **changes: Any) -> Settings:
    settings = load_settings({"JARVIS_DATA_DIR": str(tmp_path / "data"), "JARVIS_VERSION": "test"})
    changes.setdefault("web_dir", tmp_path / "no-web")
    config = config or settings.config
    if config.session == SessionConfig():
        config = config.model_copy(update={"session": SessionConfig(idle_minutes=IDLE_MINUTES)})
    changes["config"] = config
    return replace(settings, **changes)


class _Browser(TestClient):
    """Signed in as soon as the app has started, the way a person is: a PIN set as `set_pin` sets it, typed into
    `POST /api/auth/pin`. The session row and the cookie are real."""

    signed_in = True

    def __enter__(self) -> _Browser:
        super().__enter__()
        if self.signed_in and self.app.state.ready:  # type: ignore[attr-defined]
            try:
                sign_in(self)
            except BaseException:
                super().__exit__(None, None, None)
                raise
        return self


def sign_in(client: TestClient) -> None:
    settings: Settings = client.app.state.settings  # type: ignore[attr-defined]
    pin.store(settings.data_dir, PIN, settings.config.pin.min_digits)
    response = client.post("/api/auth/pin", json={"pin": PIN}, headers={"Origin": ORIGIN, "Host": "127.0.0.1:8000"})
    assert response.status_code == 200, response.text
    token = response.cookies[COOKIE]
    client.cookies.clear()
    client.cookies.set(COOKIE, token)  # with no domain, so that the socket's test address gets it too


def sign_in_to_server(data_dir: Path, url: str, origin: str | None = None) -> str:
    """For a server in its own process: the `Cookie` header of a session made through `POST /api/auth/pin`."""
    pin.store(data_dir, PIN, 6)
    headers = {"Origin": origin or url, "Connection": "close"}
    response = httpx.post(f"{url}/api/auth/pin", json={"pin": PIN}, headers=headers, timeout=30, trust_env=False)
    assert response.status_code == 200, response.text
    return f"{COOKIE}={response.cookies[COOKIE]}"


def session_of(client: TestClient) -> Session:
    """The session the client is signed in with, for a test that calls the pipeline itself."""
    return Session(session_id(client.cookies[COOKIE]), None)


def local_client(app: Any, *, signed_in: bool = True, **kwargs: Any) -> TestClient:
    """A browser on this machine, on the app's own page. `signed_in=False`: one that has not unlocked."""
    kwargs.setdefault("client", ("127.0.0.1", 50000))
    kwargs.setdefault("headers", {"Origin": ORIGIN})
    browser = _Browser(app, base_url=ORIGIN, **kwargs)
    browser.signed_in = signed_in
    return browser


@contextmanager
def running(tmp_path: Path, clock: Clock | None = None, **changes: Any) -> Iterator[TestClient]:
    """The started app, closed again afterwards."""
    with local_client(create_app(settings_for(tmp_path, **changes), clock=clock or FakeClock())) as client:
        yield client


def say(client: TestClient, text: str) -> dict[str, Any]:
    response = client.post("/api/command", json={"text": text})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def history(client: TestClient) -> list[dict[str, Any]]:
    """Newest first, read straight from the database."""

    async def read() -> list[dict[str, Any]]:
        rows = await client.app.state.db.fetch_all("SELECT * FROM history ORDER BY id DESC")  # type: ignore[attr-defined]
        return [dict(row) for row in rows]

    assert client.portal is not None
    return client.portal.call(read)


def query(client: TestClient, sql: str) -> list[dict[str, Any]]:
    async def read() -> list[dict[str, Any]]:
        rows = await client.app.state.db.fetch_all(sql)  # type: ignore[attr-defined]
        return [dict(row) for row in rows]

    assert client.portal is not None
    return client.portal.call(read)


def add_skill(skills_dir: Path, name: str, manifest: str, handler: str, **files: str) -> Path:
    """Write a skill folder. Extra files are given as `routes=...` or `migration=...`."""
    folder = skills_dir / name
    folder.mkdir(parents=True)
    (folder / "skill.yaml").write_text(manifest, encoding="utf-8")
    (folder / "handler.py").write_text(handler, encoding="utf-8")
    if "routes" in files:
        (folder / "routes.py").write_text(files["routes"], encoding="utf-8")
    if "migration" in files:
        (folder / "migrations").mkdir()
        (folder / "migrations" / "0001_start.sql").write_text(files["migration"], encoding="utf-8")
    return folder


def shipped_skills(tmp_path: Path) -> Path:
    """A copy of the wave 1 skills that a test may add folders to. Later skills are left out, so that a test can say
    exactly what is loaded."""
    target = tmp_path / "skills"
    for name in WAVE_1_SKILLS:
        ignored = shutil.ignore_patterns("tests", "__pycache__")
        shutil.copytree(ROOT / "skills" / name, target / name, ignore=ignored)
    return target
