"""An app with fake speech models and a voice check the test controls."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core import auth
from core.models import Audio
from tests.fakes.app import FakeClock, running
from tests.fakes.demo_skill import with_demo
from tests.fakes.speech import FakeStt, FakeSynth, models


@dataclass
class Check:
    """Stands in for `auth.verify_speaker`."""

    accept: bool = True
    error: Exception | None = None
    delay: float = 0
    calls: int = 0
    before: list[Any] = field(default_factory=list)

    async def __call__(self, audio: Audio) -> bool:
        self.calls += 1
        for hook in self.before:
            await hook()
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.accept


@dataclass
class App:
    client: TestClient
    stt: FakeStt
    synth: FakeSynth
    check: Check
    clock: FakeClock


@pytest.fixture
def check(monkeypatch: pytest.MonkeyPatch) -> Check:
    check = Check()
    monkeypatch.setattr(auth, "verify_speaker", check)
    return check


@pytest.fixture
def app(tmp_path: Path, check: Check) -> Iterator[App]:
    clock = FakeClock()
    with running(tmp_path, clock, skills_dir=with_demo(tmp_path)) as client:
        stt, synth = FakeStt(), FakeSynth()
        client.app.state.models = models(stt, synth)  # type: ignore[attr-defined]
        yield App(client, stt, synth, check, clock)
