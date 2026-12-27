"""The app signed in to a mock Google, for a test."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from core.context import Clock
from integrations.google import tokens
from tests.fakes.app import FakeClock, running
from tests.fakes.google_server import CLIENT_ID, CLIENT_SECRET, MockGoogle


def google_env(url: str, secret: str = CLIENT_SECRET) -> dict[str, str]:
    return {
        "JARVIS_GOOGLE_CLIENT_ID": CLIENT_ID,
        "JARVIS_GOOGLE_CLIENT_SECRET": secret,
        "JARVIS_GOOGLE_BASE_URL": url,
    }


def write_token(data_dir: Path, google: MockGoogle, now: datetime, lasts: int = 3600) -> tokens.Tokens:
    access, refresh = google.state.issue()
    saved = tokens.Tokens(access, refresh, (now + timedelta(seconds=lasts)).isoformat())
    tokens.save(data_dir, saved)
    return saved


@contextmanager
def google_app(
    tmp_path: Path, *, signed_in: bool = True, clock: Clock | None = None, **changes: Any
) -> Iterator[tuple[TestClient, MockGoogle]]:
    clock = clock or FakeClock()
    with MockGoogle() as google:
        if signed_in:
            write_token(tmp_path / "data", google, clock.utcnow())
        changes.setdefault("env", google_env(google.url))
        with running(tmp_path, clock, **changes) as client:
            yield client, google
