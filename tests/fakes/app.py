"""Build the app for a test: its own data folder, a local client and, if wanted, a fixed time."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from core.app import create_app
from core.config import ROOT, Config, Settings, load_settings
from core.context import Clock

ORIGIN = "http://127.0.0.1:8000"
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
    if config:
        changes["config"] = config
    return replace(settings, **changes)


def local_client(app: Any, **kwargs: Any) -> TestClient:
    """A browser on this machine, on the app's own page."""
    kwargs.setdefault("client", ("127.0.0.1", 50000))
    kwargs.setdefault("headers", {"Origin": ORIGIN})
    return TestClient(app, base_url=ORIGIN, **kwargs)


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
    """A copy of `skills/` that a test may add folders to."""
    target = tmp_path / "skills"
    shutil.copytree(ROOT / "skills", target, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    return target
