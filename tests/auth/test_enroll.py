"""Set-up of face and voice (R-075, R-080, R-194, BL-03, BS-09, D-046)."""

from __future__ import annotations

import io
import shutil
from typing import Any

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient

from core import audio, auth
from core.config import ROOT
from core.models import Audio, ModelUnavailable
from tests.auth.conftest import App
from tests.auth.helpers import code, enrol_face, pin_try, sample, start
from tests.fakes import faces
from tests.fakes.app import PIN, local_client, query, sign_in

CLIP = "audio/webm;codecs=opus"


@pytest.fixture
def unlocked(client: TestClient) -> TestClient:
    pin_try(client)
    return client


def webm(seconds: float) -> bytes:
    """A synthetic clip: noise, which the speech detector takes for speech."""
    out = io.BytesIO()
    with av.open(out, mode="w", format="webm") as container:
        stream = container.add_stream("libopus", rate=48_000)
        samples = (np.random.default_rng(1).standard_normal(int(48_000 * seconds)) * 6000).astype(np.int16)
        for at in range(0, len(samples), 960):
            frame = av.AudioFrame.from_ndarray(samples[at : at + 960].reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate, frame.pts = 48_000, at
            container.mux(stream.encode(frame))
        container.mux(stream.encode(None))
    return out.getvalue()


def clip(client: TestClient, id: str, source: str = "phone", data: bytes | None = None) -> Any:
    return sample(client, id, data if data is not None else webm(2), source, CLIP)


def enrol_voice(client: TestClient, source: str, count: int = 10) -> None:
    id = start(client, "voice").json()["id"]
    for _ in range(count):
        assert clip(client, id, source).status_code == 200
    assert client.post(f"/api/enroll/{id}/finish").json() == {"saved": count}


def sources(client: TestClient) -> dict[str, int]:
    rows = query(client, "SELECT source, count(*) AS n FROM profiles WHERE kind = 'voice' GROUP BY source")
    return {row["source"]: row["n"] for row in rows}


def test_starting_needs_a_session_and_the_pin(client: TestClient) -> None:
    """BS-09, R-075."""
    assert code(start(client)) == (401, "locked")
    pin_try(client)
    assert code(start(client, typed="000000")) == (401, "no_match")
    assert start(client).json() | {"id": ""} == {"id": "", "min": 5, "max": 10}


def test_wrong_pins_at_set_up_count_and_lock(unlocked: TestClient) -> None:
    for _ in range(5):
        assert code(start(unlocked, typed="000000")) == (401, "no_match")
    assert code(start(unlocked)) == (429, "pin_locked")


def test_it_belongs_to_the_session_that_started_it(unlocked: TestClient) -> None:
    id = start(unlocked).json()["id"]
    other = local_client(unlocked.app, signed_in=False)
    other.portal = unlocked.portal
    sign_in_again = other.post("/api/auth/pin", json={"pin": PIN})
    assert sign_in_again.status_code == 200
    for response in (
        sample(other, id, faces.photo()),
        other.post(f"/api/enroll/{id}/finish"),
        other.delete(f"/api/enroll/{id}"),
    ):
        assert code(response) == (404, "not_found")
    assert sample(unlocked, id, faces.photo()).json() == {"count": 1}


def test_a_new_one_replaces_it_and_it_ends_after_ten_minutes(jarvis: App, unlocked: TestClient) -> None:
    first = start(unlocked).json()["id"]
    second = start(unlocked).json()["id"]
    assert code(sample(unlocked, first, faces.photo())) == (404, "not_found")
    jarvis.clock.advance(10 * 60 - 1)
    assert sample(unlocked, second, faces.photo()).status_code == 200
    jarvis.clock.advance(1)
    assert code(sample(unlocked, second, faces.photo())) == (404, "not_found")


def test_locking_drops_it(unlocked: TestClient) -> None:
    start(unlocked)
    unlocked.post("/api/auth/lock")
    assert unlocked.app.state.enrolments == {}  # type: ignore[attr-defined]


@pytest.mark.parametrize("source", [None, "tv"])
def test_every_sample_says_which_device(unlocked: TestClient, source: str | None) -> None:
    id = start(unlocked).json()["id"]
    assert code(sample(unlocked, id, faces.photo(), source)) == (400, "bad_request")


@pytest.mark.parametrize(
    ("image", "says"), [(faces.photo("nobody"), "no face"), (faces.photo("two"), "more than one"), (b"x", "read")]
)
def test_a_photo_without_one_face_is_not_taken(unlocked: TestClient, image: bytes, says: str) -> None:
    id = start(unlocked).json()["id"]
    response = sample(unlocked, id, image)
    assert code(response) == (400, "bad_request")
    assert says in response.json()["error"]["message"]
    assert sample(unlocked, id, faces.photo()).json() == {"count": 1}


def test_below_the_minimum_saves_nothing_and_keeps_the_samples(unlocked: TestClient) -> None:
    id = start(unlocked).json()["id"]
    for _ in range(4):
        sample(unlocked, id, faces.photo())
    assert code(unlocked.post(f"/api/enroll/{id}/finish")) == (400, "bad_request")
    assert query(unlocked, "SELECT * FROM profiles") == []
    sample(unlocked, id, faces.photo())
    assert unlocked.post(f"/api/enroll/{id}/finish").json() == {"saved": 5}
    assert code(unlocked.post(f"/api/enroll/{id}/finish")) == (404, "not_found")


def test_no_more_than_the_maximum(unlocked: TestClient) -> None:
    id = start(unlocked).json()["id"]
    for _ in range(10):
        assert sample(unlocked, id, faces.photo()).status_code == 200
    assert code(sample(unlocked, id, faces.photo())) == (400, "bad_request")


def test_a_new_face_replaces_the_old_one(unlocked: TestClient) -> None:
    enrol_face(unlocked, faces.photo("first"))
    enrol_face(unlocked, faces.photo("second"), 6)
    assert len(query(unlocked, "SELECT * FROM profiles WHERE kind = 'face'")) == 6


def test_voice_replaces_only_the_mics_it_heard(unlocked: TestClient) -> None:
    """BL-03."""
    enrol_voice(unlocked, "phone")
    enrol_voice(unlocked, "laptop", 11)
    assert sources(unlocked) == {"phone": 10, "laptop": 11}
    enrol_voice(unlocked, "phone", 12)
    assert sources(unlocked) == {"phone": 12, "laptop": 11}
    assert unlocked.get("/api/enroll/voice/prompts").json()["saved"] == {"phone": 12, "laptop": 11}


@pytest.mark.parametrize(
    ("data", "status"),
    [(b"not audio", 400), (webm(0.3), 400), (b"", 400), (webm(33), 413)],
    ids=["not audio", "too little speech", "empty", "too long"],
)
def test_an_unusable_clip_is_not_taken(jarvis: App, unlocked: TestClient, data: bytes, status: int) -> None:
    id = start(unlocked, "voice").json()["id"]
    assert clip(unlocked, id, data=data).status_code == status
    assert jarvis.speaker.heard == []


def test_a_model_that_cannot_use_a_clip_says_so(jarvis: App, unlocked: TestClient) -> None:
    def nothing(sound: Audio) -> None:
        raise ValueError("nothing left after trimming")

    jarvis.speaker.embed = nothing  # type: ignore[assignment]
    id = start(unlocked, "voice").json()["id"]
    assert code(clip(unlocked, id)) == (400, "bad_request")


def test_prompts_are_real_commands_with_every_name(jarvis: App, tmp_path: Any) -> None:
    """R-194, also for a personality added later."""
    folder = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities", folder)
    shutil.copytree(folder / "yuki", folder / "friday")
    manifest = folder / "friday" / "personality.yaml"
    text = manifest.read_text(encoding="utf-8").replace("name: Yuki", "name: Friday")
    manifest.write_text("\n".join(line for line in text.splitlines() if not line.startswith("also_heard_as")), "utf-8")
    with jarvis.start(personalities_dir=folder) as client:
        sign_in(client)
        prompts = client.get("/api/enroll/voice/prompts").json()["prompts"]
    assert len(prompts) == 10
    for name in ("Jarvis", "Yuki", "Friday"):
        assert any(prompt.startswith(f"{name}, ") for prompt in prompts)
    assert not any("{" in prompt for prompt in prompts)


async def test_the_speaker_check(jarvis: App, unlocked: TestClient) -> None:
    assert unlocked.portal is not None
    sound = np.zeros(16_000, dtype=np.float32)

    def check() -> bool:
        return bool(unlocked.portal.call(auth.verify_speaker, sound))  # type: ignore[union-attr]

    assert check() is False  # no voice profile
    enrol_voice(unlocked, "phone")
    assert check() is True
    jarvis.speaker.who = "stranger"
    assert check() is False
    jarvis.speaker.who = "owner"
    jarvis.speaker.model_id = "newer"
    assert check() is False  # enrol again
    jarvis.speaker.model_id = "fake-speaker"
    unlocked.app.state.models = None  # type: ignore[attr-defined]
    with pytest.raises(ModelUnavailable):
        check()


def test_a_synthetic_clip_counts_as_speech() -> None:
    assert audio.speech_seconds(audio.decode(webm(2), CLIP)) >= 1
