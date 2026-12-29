"""Set lines as audio, the filler, and each personality's own voice (R-053, R-096, R-097), with fake voices."""

import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.pipeline import NOT_UNDERSTOOD
from tests.fakes.app import FakeClock, local_client, settings_for
from tests.fakes.speech import FakeSynth, models

from .socket import answer, connect

FILLER = "Let me check."


@dataclass
class App:
    client: TestClient
    piper: FakeSynth
    kokoro: FakeSynth
    cache: Path


def start(tmp_path: Path, kokoro: FakeSynth | None = None) -> Iterator[App]:
    piper, kokoro = FakeSynth(), kokoro or FakeSynth()
    settings = settings_for(tmp_path)
    app = create_app(settings, models(None, piper, kokoro), FakeClock())
    with local_client(app) as client:
        yield App(client, piper, kokoro, settings.data_dir / "audio")


def said(synth: FakeSynth) -> list[str]:
    return [text for text, _, _ in synth.said]


def warmed(app: App) -> None:
    """Until nothing more has been made for a moment."""
    deadline, count = time.monotonic() + 30, -1
    while count != len(app.piper.said) + len(app.kokoro.said) or not count:
        assert time.monotonic() < deadline
        count = len(app.piper.said) + len(app.kokoro.said)
        time.sleep(0.3)


def spoken(socket: Any, id: str, text: str) -> tuple[str, list[tuple[bool, bytes]]]:
    socket.send_json({"type": "text", "id": id, "text": text})
    reply = answer(socket, id)["reply"]
    frames = []
    while (message := socket.receive_json())["type"] == "audio":
        frames.append((message["filler"], socket.receive_bytes()))
    assert message == {"type": "audio.end", "id": id, "ok": True}
    return reply, frames


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    yield from start(tmp_path)


def test_set_lines_are_made_ahead_and_played_without_synthesis(app: App) -> None:
    warmed(app)
    assert {FILLER, "Hi, I'm here.", "Noted.", NOT_UNDERSTOOD} <= set(said(app.kokoro))
    assert ("Hi, I'm here.", "jf_alpha", 1.12) in app.kokoro.said
    assert "Online and listening." in said(app.piper)
    assert list(app.cache.glob("*.wav"))
    app.piper.said.clear()
    app.kokoro.said.clear()
    with connect(app.client) as socket:
        for id, text in (("c1", "Yuki, how are you"), ("c2", "tell me a monologue"), ("c3", "Jarvis")):
            _, frames = spoken(socket, id, text)
            assert frames and not any(filler for filler, _ in frames)
    assert app.piper.said == app.kokoro.said == []


def test_each_is_answered_in_their_own_voice_with_a_filler_before_a_live_line(app: App) -> None:
    warmed(app)
    app.piper.said.clear()
    app.kokoro.said.clear()
    before = len(list(app.cache.glob("*.wav")))
    with connect(app.client) as socket:
        reply, frames = spoken(socket, "c1", "Yuki, what time is it")
        site: Any = app.client.app
        fillers = site.state.personalities.get("yuki").filler  # any of hers
        assert frames[0] in [(True, b"RIFF" + line.encode()) for line in fillers]
        assert frames[1:] == [(False, b"RIFF" + reply.encode())]
        assert said(app.kokoro) == [reply] and not app.piper.said
        reply, frames = spoken(socket, "c2", "Jarvis, what time is it")
        assert frames == [(False, b"RIFF" + reply.encode())]
        assert said(app.piper) == [reply]
    assert len(list(app.cache.glob("*.wav"))) == before  # a live answer is not kept


def test_a_changed_line_is_made_again(tmp_path: Path) -> None:
    for first in start(tmp_path):
        warmed(first)
    for again in start(tmp_path):
        time.sleep(0.5)
        assert again.kokoro.said == again.piper.said == []  # all kept from the first start
        active = again.client.app.state.personalities  # type: ignore[attr-defined]
        jarvis = active.get("jarvis")
        object.__setattr__(jarvis, "greetings", ("A new greeting.",))
        assert again.client.portal is not None
        again.client.portal.call(again.client.app.state.voice.warm)  # type: ignore[attr-defined,call-arg]
        assert said(again.piper) == ["A new greeting."]


def test_start_and_health_do_not_wait_for_the_lines(tmp_path: Path) -> None:
    slow = FakeSynth(before=lambda text: time.sleep(0.2))
    settings = settings_for(tmp_path)
    started = time.monotonic()
    with local_client(create_app(settings, models(None, slow, slow), FakeClock())) as client:
        assert client.get("/api/health").status_code == 200
        assert time.monotonic() - started < 3


def test_a_missing_voice_does_not_stop_the_others(tmp_path: Path) -> None:
    broken = FakeSynth()
    broken.missing = True
    for app in start(tmp_path, kokoro=broken):
        warmed(app)
        assert "Online and listening." in said(app.piper)
        assert app.client.get("/api/health").status_code == 200
