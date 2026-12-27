"""The real Resemblyzer, enrolling over HTTP and checking a clip (R-193, R-076).

The audio is synthetic (Piper voices): this shows that the flow works and tells two synthetic voices apart. It does not
show that Jarvis recognises any person, and it says nothing about the cutoff for real voices (R-084).
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from functools import partial
from pathlib import Path

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient

from core import audio, auth
from core.app import create_app
from core.auth import pin, profiles
from core.auth.models import Resemblyzer
from core.config import Config
from core.models import Models
from tests.auth import downloads
from tests.auth.conftest import auth_settings
from tests.auth.helpers import pin_try, sample, start
from tests.fakes.app import PIN, local_client

pytestmark = [
    pytest.mark.models,
    # Old calls inside resemblyzer and its packages, not ours.
    pytest.mark.filterwarnings("ignore::DeprecationWarning", "ignore::FutureWarning", "ignore::UserWarning"),
]

CLIP = "audio/webm;codecs=opus"
ENROL = [
    "Jarvis, what time is it",
    "Yuki, what's the date today",
    "Jarvis, read my last note",
    "Yuki, how are you this evening",
    "Jarvis, note buy milk and bread",
    "Yuki, read my recent notes",
    "Jarvis, turn on the desk light",
    "Yuki, what is on my calendar today",
    "Jarvis, do I have any unread mail",
    "Yuki, tell me a monologue",
]
LATER = [
    "Jarvis, what is the status of the server",
    "Yuki, add dentist on Friday at five",
    "Jarvis, add oil change on Friday at 3 pm",  # the closest "norman" came to "joe" (TF-10)
]


def say(voice: str, text: str) -> bytes:
    """A synthetic clip as a browser would send it."""
    from piper import PiperVoice  # type: ignore[import-not-found]  # in the image only

    model, config = downloads.VOICES[voice]
    downloads.fetch(config, f"{voice}.onnx.json")
    speaker = PiperVoice.load(str(downloads.fetch(model, f"{voice}.onnx")))
    chunks = list(speaker.synthesize(text))
    samples = np.concatenate([chunk.audio_int16_array for chunk in chunks])
    out = io.BytesIO()
    with av.open(out, mode="w", format="webm") as container:
        stream = container.add_stream("libopus", rate=48_000)
        resampler = av.AudioResampler(format="s16", layout="mono", rate=48_000)
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = chunks[0].sample_rate
        for resampled in [*resampler.resample(frame), *resampler.resample(None)]:
            container.mux(stream.encode(resampled))
        container.mux(stream.encode(None))
    return out.getvalue()


@pytest.fixture(scope="module")
def model() -> Resemblyzer:
    found = Resemblyzer()
    found.load()
    return found


@pytest.fixture
def client(tmp_path: Path, model: Resemblyzer) -> Iterator[TestClient]:
    pin.store(tmp_path / "data", PIN, 6)
    models = Models(stt=None, speaker=model, face=None, synth={})  # type: ignore[arg-type]
    with local_client(create_app(auth_settings(tmp_path), models), signed_in=False) as running:
        yield running


def test_the_enrolled_voice_passes_and_other_voices_do_not(client: TestClient, model: Resemblyzer) -> None:
    pin_try(client)
    id = start(client, "voice").json()["id"]
    for text in ENROL:
        response = sample(client, id, say("joe", text), "laptop", CLIP)
        assert response.status_code == 200, response.text
    assert client.post(f"/api/enroll/{id}/finish").json() == {"saved": len(ENROL)}
    assert client.portal is not None
    db = client.app.state.db  # type: ignore[attr-defined]
    stored = client.portal.call(partial(profiles.load, db, "voice", model.model_id))
    for voice, expected in (("joe", True), ("norman", False), ("ljspeech", False)):
        for text in LATER:
            sound = audio.decode(say(voice, text), CLIP)
            score = profiles.voice_score(model.embed(sound), stored)
            print(f"\nResemblyzer, synthetic {voice}: {score:.3f} (cutoff {Config().voice_check.cutoff})")
            assert client.portal.call(auth.verify_speaker, sound) is expected, (voice, score)


def test_silence_is_not_taken_as_a_sample(client: TestClient, model: Resemblyzer) -> None:
    pin_try(client)
    id = start(client, "voice").json()["id"]
    out = io.BytesIO()
    with av.open(out, mode="w", format="webm") as container:
        stream = container.add_stream("libopus", rate=48_000)
        quiet = av.AudioFrame.from_ndarray(np.zeros((1, 96_000), dtype=np.int16), format="s16", layout="mono")
        quiet.sample_rate = 48_000
        container.mux(stream.encode(quiet))
        container.mux(stream.encode(None))
    assert sample(client, id, out.getvalue(), "phone", CLIP).status_code == 400
    with pytest.raises(ValueError):
        model.embed(np.zeros(32_000, dtype=np.float32))
