"""The app with fake face and speaker models, the real 20 minute session and a clock the test moves."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.auth import pin
from core.config import Config, Settings
from core.models import Models
from tests.fakes import faces
from tests.fakes.app import PIN, FakeClock, local_client, settings_for


def auth_settings(tmp_path: Path, config: Config | None = None, **changes: Any) -> Settings:
    """As shipped unless `config` is given: unlike `settings_for`, the session really ends after 20 minutes."""
    return replace(settings_for(tmp_path, **changes), config=config or Config())


class App:
    """One data folder. `start` it again to see what survives a restart."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.clock = FakeClock()
        self.face = faces.FakeFace()
        self.speaker = faces.FakeSpeaker()
        self.models: Models | None = faces.models(self.face, self.speaker)

    @contextmanager
    def start(self, *, signed_in: bool = False, config: Config | None = None, **changes: Any) -> Iterator[TestClient]:
        app = create_app(auth_settings(self.tmp_path, config, **changes), self.models, self.clock)
        with local_client(app, signed_in=signed_in) as client:
            yield client


@pytest.fixture
def jarvis(tmp_path: Path) -> App:
    return App(tmp_path)


@pytest.fixture
def client(jarvis: App) -> Iterator[TestClient]:
    """Started, with the PIN set and nobody signed in."""
    pin.store(jarvis.tmp_path / "data", PIN, 6)
    with jarvis.start() as started:
        yield started
