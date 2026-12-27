"""Real Piper and faster-whisper. Every clip here is SYNTHETIC: Piper's voice, encoded as a browser would.

The voice check is replaced (it has its own model tests), so this shows speech in, command run and speech out.
Run: `python scripts/test_models.py -k voice -s`.
"""

import io
import time
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from core import audio as core_audio
from core import auth
from core.config import load_settings
from core.models import Audio, Models, ModelUnavailable, SpeechToText, Synthesiser
from core.pipeline import TOO_SHORT
from core.text import normalize
from core.voice import load_models
from core.voice.synth import DEFAULT_VOICE
from tests.auth.test_models_voice import CLIP as SAID
from tests.auth.test_models_voice import say as auth_say
from tests.fakes.app import query, running
from tests.fakes.demo_skill import calls, with_demo
from tests.fakes.speech import MIMES, RATE, encode

from .socket import audio, connect, speak, typed

pytestmark = pytest.mark.models

Loaded = tuple[SpeechToText, Synthesiser]


@pytest.fixture(scope="module")
def speech() -> Loaded:
    started = time.monotonic()
    stt, synth = load_models(load_settings())
    try:
        stt.transcribe(np.zeros(16_000, dtype=np.float32), [])
        synth["piper"].synthesize("Ready.", DEFAULT_VOICE, 1.0)
    except ModelUnavailable as exc:
        pytest.fail(f"models not available: {exc}")
    print(f"\nload and first use: {time.monotonic() - started:.1f} s")
    return stt, synth["piper"]


@pytest.fixture
def client(tmp_path: Path, speech: Loaded, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    async def accept(samples: Audio) -> bool:
        return True

    monkeypatch.setattr(auth, "verify_speaker", accept)
    with running(tmp_path, skills_dir=with_demo(tmp_path)) as running_client:
        stt, piper = speech
        none: Any = None
        running_client.app.state.models = Models(stt=stt, speaker=none, face=none, synth={"piper": piper})  # type: ignore[attr-defined]
        yield running_client


def synthetic(speech: Loaded, text: str, mime: str) -> bytes:
    """SYNTHETIC speech in the container a browser would send."""
    with wave.open(io.BytesIO(speech[1].synthesize(text, DEFAULT_VOICE, 1.0))) as heard:
        rate = heard.getframerate()
        samples = np.frombuffer(heard.readframes(heard.getnframes()), dtype="<i2").astype(np.float32) / 32768
    at = np.arange(int(len(samples) * RATE / rate)) * rate / RATE
    return encode(np.interp(at, np.arange(len(samples)), samples).astype(np.float32), mime)


def say(speech: Loaded, voice: str, text: str) -> bytes:
    """SYNTHETIC speech by one of the test voices; "amy" is the one the app ships."""
    return synthetic(speech, text, SAID) if voice == "amy" else auth_say(voice, text)


def run(socket: Any, id: str, speech: Loaded, text: str, mime: str) -> dict[str, Any]:
    data = synthetic(speech, text, mime)
    seconds = core_audio.speech_seconds(core_audio.decode(data, mime))
    started = time.monotonic()
    result = speak(socket, id, data, mime)
    took = time.monotonic() - started
    print(f"\n{mime} synthetic {text!r}: {seconds:.2f} s speech, {took:.2f} s, heard {result.get('heard')!r}")
    return result


@pytest.mark.parametrize("mime", MIMES)
def test_spoken_commands_run(client: TestClient, speech: Loaded, mime: str) -> None:
    with connect(client) as socket:
        time_of_day = run(socket, "c1", speech, "Jarvis, what time is it?", mime)
        assert time_of_day["action"] == "clock.time"
        frames, ok = audio(socket, "c1")
        note = run(socket, "c2", speech, "Jarvis, note call the dentist on Friday.", mime)
        assert note["action"] == "notes.add"
        audio(socket, "c2")
        lamp = run(socket, "c3", speech, "Jarvis, turn lamp on.", mime)
        assert lamp["action"] == "demo.switch_on"
    saved = [row["text"] for row in query(client, "SELECT text FROM notes")]
    assert saved == [note["heard"].split("note ", 1)[1]]  # stored as transcribed (R-093)
    assert ok and frames
    with wave.open(io.BytesIO(frames[0])) as reply:
        assert reply.getframerate() == 22_050 and reply.getnframes() > 10_000  # a real Piper reply


def test_a_name_switches_and_the_hints_spell_it(client: TestClient, speech: Loaded) -> None:
    with connect(client) as socket:
        result = run(socket, "c1", speech, "Yuki, what's the date?", "audio/mp4")
    assert (result["personality"], result["action"]) == ("yuki", "clock.date")


@pytest.mark.parametrize("mime", MIMES)
def test_a_short_spoken_yes_asks_for_a_tap_and_a_longer_one_runs(client: TestClient, speech: Loaded, mime: str) -> None:
    with connect(client) as socket:
        typed(socket, "c1", "launch rocket")
        audio(socket, "c1")
        client.app.state.clock.advance(1)  # type: ignore[attr-defined]  # the clip begins after the question
        short = run(socket, "c2", speech, "Yes.", mime)
        assert (short["status"], short["reply"]) == ("confirm", TOO_SHORT)
        audio(socket, "c2")
        assert calls() == []
        longer = run(socket, "c3", speech, "Jarvis, yes.", mime)
        assert longer["reply"] == "Launched.", longer
    assert calls() == [("launch",)]


@pytest.mark.parametrize("seconds", [0.2, 2.0], ids=["short-noise", "noise"])
def test_noise_runs_nothing(client: TestClient, seconds: float) -> None:
    noise = np.random.default_rng(1).normal(0, 0.05, int(RATE * seconds)).astype(np.float32)
    with connect(client) as socket:
        result = speak(socket, "c1", encode(noise, "audio/mp4"))
    print(f"\nnoise {seconds} s: {result['status']} heard {result['heard']!r}: {result['reply']}")
    assert (result["status"], result["personality"]) == ("rejected", "jarvis")  # asked to repeat, no switch
    assert query(client, "SELECT * FROM notes") == []


def test_silence_asks_again(client: TestClient) -> None:
    with connect(client) as socket:
        assert speak(socket, "c1", encode(np.zeros(RATE, dtype=np.float32), "audio/mp4"))["status"] == "rejected"


@pytest.mark.parametrize("voice", ["amy", "joe", "norman"])
def test_the_last_name_hinted_is_heard_at_the_start(speech: Loaded, voice: str) -> None:
    """AC-17: after the bare list "Jarvis, Yuki", "Yuki" was mostly left out. New names count as much as ours."""
    for names in (["Jarvis", "Yuki"], ["Jarvis", "Yuki", "Friday"]):
        for text in ("what time is it?", "note buy more coffee."):
            sound = say(speech, voice, f"{names[-1]}, {text}")
            heard = speech[0].transcribe(core_audio.decode(sound, SAID), names)
            print(f"\nsynthetic {voice}, hinting {names}: heard {heard!r}")
            assert normalize(heard).split()[0] == names[-1].lower(), heard


@pytest.mark.parametrize("seconds", [0.2, 2.0, 8.0])
def test_the_hint_puts_no_words_into_silence_or_noise(speech: Loaded, seconds: float) -> None:
    noise = np.random.default_rng(1).normal(0, 0.05, int(16_000 * seconds)).astype(np.float32)
    for sound in (np.zeros_like(noise), noise):
        assert speech[0].transcribe(sound, ["Jarvis", "Yuki"]) == ""
