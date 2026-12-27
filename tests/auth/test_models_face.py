"""The real YuNet and SFace, enrolling and unlocking over HTTP (R-067, R-193).

This shows that the flow works on public-domain portraits of two astronauts. It does not show that Jarvis recognises
anyone: that needs tests with the real person and others (R-082 to R-084).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt
import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.auth import pin, profiles
from core.auth.models import SFace
from core.config import Config
from core.images import ImageError
from core.models import FaceError, Models
from tests.auth import downloads, jpegs
from tests.auth.conftest import auth_settings
from tests.auth.helpers import code, enrol_face, face_try, pin_try, start
from tests.fakes.app import PIN, local_client, query

pytestmark = pytest.mark.models

Picture = npt.NDArray[np.uint8]


def jpeg(picture: Picture) -> bytes:
    done, data = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 90])
    assert done
    return data.tobytes()


def photo(source: tuple[str, str], name: str) -> bytes:
    return downloads.fetch(source, f"{name}.jpg").read_bytes()


def picture(data: bytes) -> Picture:
    found = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert found is not None
    return found.astype(np.uint8)


@pytest.fixture(scope="module")
def model() -> SFace:
    found = SFace(Path(Config().models_dir))
    found.load()
    return found


@pytest.fixture
def client(tmp_path: Path, model: SFace) -> Iterator[TestClient]:
    pin.store(tmp_path / "data", PIN, 6)
    models = Models(stt=None, speaker=None, face=model, synth={})  # type: ignore[arg-type]
    with local_client(create_app(auth_settings(tmp_path), models), signed_in=False) as running:
        yield running


def test_the_same_person_scores_above_the_cutoff_and_another_below(model: SFace) -> None:
    stored = [model.embed(photo(downloads.SAME_1, "same-1"))]
    same = profiles.face_score(model.embed(photo(downloads.SAME_2, "same-2")), stored)
    other = profiles.face_score(model.embed(photo(downloads.OTHER, "other")), stored)
    print(f"\nSFace cosine: same person {same:.3f}, another person {other:.3f}, cutoff {Config().face.cutoff}")
    assert same >= Config().face.cutoff > other


def test_enrol_then_unlock_with_another_photo_of_the_same_person(client: TestClient) -> None:
    pin_try(client)
    enrol_face(client, photo(downloads.SAME_1, "same-1"))
    assert len(query(client, "SELECT * FROM profiles WHERE model = 'sface_2021dec'")) == 5
    client.post("/api/auth/lock")
    assert code(face_try(client, photo(downloads.OTHER, "other"))) == (401, "no_match")
    assert code(client.get("/api/personalities")) == (401, "locked")
    assert face_try(client, photo(downloads.SAME_2, "same-2")).json() == {"unlocked": True}
    assert client.get("/api/personalities").status_code == 200


def test_a_phone_sized_portrait_is_found(model: SFace) -> None:
    large = cv2.resize(picture(photo(downloads.SAME_1, "same-1")), None, fx=2.5, fy=2.5)
    head = large[int(large.shape[0] * 0.15) : int(large.shape[0] * 0.55), int(large.shape[1] * 0.2) :]
    assert model.embed(jpeg(head.astype(np.uint8))).shape == (128,)


def test_no_face_and_two_faces_are_refused(model: SFace, client: TestClient) -> None:
    noise = np.random.default_rng(1).integers(0, 255, (480, 640, 3)).astype(np.uint8)
    first, second = (
        picture(photo(source, name)) for source, name in ((downloads.SAME_1, "same-1"), (downloads.OTHER, "other"))
    )
    height = min(first.shape[0], second.shape[0])
    both = np.hstack([first[:height], second[:height]]).astype(np.uint8)
    for image, faces in ((jpeg(noise), 0), (jpeg(both), 2)):
        with pytest.raises(FaceError) as refused:
            model.embed(image)
        assert refused.value.faces == faces
    pin_try(client)
    id = start(client).json()["id"]
    for image in (jpeg(noise), jpeg(both)):
        headers = {"Content-Type": "image/jpeg", "X-Source": "laptop"}
        assert client.post(f"/api/enroll/{id}/sample", content=image, headers=headers).status_code == 400


def test_a_progressive_photo_with_phone_metadata_is_read_and_a_many_scan_one_is_not(model: SFace) -> None:
    """BS-38."""
    plain = picture(photo(downloads.SAME_1, "same-1"))
    done, data = cv2.imencode(".jpg", plain, [cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
    assert done
    phone = jpegs.phone_like(64, 48)  # only its metadata is borrowed
    last = b"made for a test"
    metadata = phone[2 : phone.index(last) + len(last)]
    assert model.embed(b"\xff\xd8" + metadata + data.tobytes()[2:]).shape == (128,)
    with pytest.raises(ImageError):
        model.embed(jpegs.many_scans(75_000))
