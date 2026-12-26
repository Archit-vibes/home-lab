"""Face unlock with a fake model (R-067, R-081, R-184, BS-03, BS-04). Real faces: test_models_face.py."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from core.models import ModelUnavailable
from tests.auth.conftest import App
from tests.auth.helpers import code, enrol_face, face_try, pin_try, sample, start
from tests.fakes import faces
from tests.fakes.app import query


@pytest.fixture
def enrolled(jarvis: App, client: TestClient) -> TestClient:
    """A stored face, and locked again."""
    pin_try(client)
    enrol_face(client, faces.photo("owner"))
    client.post("/api/auth/lock")
    jarvis.face.seen.clear()
    return client


def test_the_enrolled_face_unlocks_and_another_does_not(enrolled: TestClient) -> None:
    assert enrolled.get("/api/auth/status").json()["methods"] == ["face", "pin"]
    assert code(face_try(enrolled, faces.photo("stranger"))) == (401, "no_match")
    assert code(enrolled.get("/api/personalities")) == (401, "locked")
    assert face_try(enrolled, faces.photo("owner")).json() == {"unlocked": True}
    assert enrolled.get("/api/personalities").status_code == 200


@pytest.mark.parametrize(
    ("image", "says"),
    [
        (faces.photo("nobody"), "no face"),
        (faces.photo("two"), "more than one"),
        (b"\x89PNG\r\n\x1a\n" + bytes(64), "cannot be read"),
        (b"", "cannot be read"),
    ],
    ids=["no face", "two faces", "not a JPEG", "empty"],
)
def test_what_does_not_show_one_face_is_refused(enrolled: TestClient, image: bytes, says: str) -> None:
    response = face_try(enrolled, image)
    assert code(response) == (401, "no_match")
    assert says in response.json()["error"]["message"]


def test_more_than_12_megapixels_is_refused_before_the_model_sees_it(jarvis: App, enrolled: TestClient) -> None:
    """BS-04."""
    huge = faces.photo("owner", width=4001, height=3000)
    assert code(face_try(enrolled, huge)) == (401, "no_match")
    pin_try(enrolled)
    id = start(enrolled).json()["id"]
    assert code(sample(enrolled, id, huge)) == (400, "bad_request")
    assert jarvis.face.seen == []
    assert sample(enrolled, id, faces.photo("owner", width=4000, height=3000)).status_code == 200


def test_face_tries_lock_on_their_own_counter(jarvis: App, enrolled: TestClient) -> None:
    """BS-03, D-047."""
    for _ in range(5):
        assert code(face_try(enrolled, faces.photo("stranger"))) == (401, "no_match")
    response = face_try(enrolled, faces.photo("owner"))
    assert code(response) == (429, "pin_locked")
    assert "PIN" in response.json()["error"]["message"]
    assert pin_try(enrolled).status_code == 200  # the PIN still works
    enrolled.post("/api/auth/lock")
    assert code(face_try(enrolled, faces.photo("owner"))) == (429, "pin_locked")  # also after the PIN was used
    jarvis.clock.advance(15 * 60 + 1)
    assert face_try(enrolled, faces.photo("owner")).status_code == 200


def test_parallel_face_tries_cannot_pass_the_limit(jarvis: App, enrolled: TestClient) -> None:
    """BS-03."""
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda _: face_try(enrolled, faces.photo("stranger")).status_code, range(8)))
    assert answers.count(401) <= 5 and set(answers) <= {401, 429, 503}
    assert len(jarvis.face.seen) == answers.count(401)


def test_with_no_stored_face_nothing_is_counted(client: TestClient) -> None:
    for _ in range(7):
        assert code(face_try(client, faces.photo())) == (401, "no_match")
    assert query(client, "SELECT * FROM settings WHERE key LIKE 'face%'") == []


def test_a_face_of_an_older_model_does_not_count(jarvis: App, enrolled: TestClient) -> None:
    jarvis.face.model_id = "newer"
    assert "face" not in enrolled.get("/api/auth/status").json()["methods"]
    assert code(face_try(enrolled, faces.photo("owner"))) == (401, "no_match")


def test_an_unavailable_model_is_said_and_not_counted(jarvis: App, enrolled: TestClient) -> None:
    def missing() -> None:
        raise ModelUnavailable("gone")

    jarvis.face.load = missing  # type: ignore[attr-defined]
    assert enrolled.get("/api/auth/status").json()["methods"] == ["pin"]
    for _ in range(7):
        assert code(face_try(enrolled, faces.photo("owner"))) == (503, "unavailable")
    assert query(enrolled, "SELECT * FROM settings WHERE key LIKE 'face%'") == []
    pin_try(enrolled)
    assert code(start(enrolled)) == (503, "unavailable")


def test_without_models_only_the_pin_works(jarvis: App, enrolled: TestClient) -> None:
    jarvis.models = None
    with jarvis.start() as client:
        assert client.get("/api/auth/status").json()["methods"] == ["pin"]
        assert code(face_try(client, faces.photo("owner"))) == (503, "unavailable")


@pytest.mark.parametrize("kind", ["image/png", "application/json", "text/plain"])
def test_only_a_jpeg_body_is_taken(enrolled: TestClient, kind: str) -> None:
    response = enrolled.post("/api/auth/face", content=faces.photo(), headers={"Content-Type": kind})
    assert code(response) == (400, "bad_request")


def test_no_photo_is_kept_anywhere(jarvis: App, client: TestClient) -> None:
    """R-081, R-184, R-150: after a success, a refusal, a model error and a set-up given up."""
    pin_try(client)
    marked = faces.photo("owner-marker-31337")
    enrol_face(client, marked)
    client.post("/api/auth/lock")
    face_try(client, faces.photo("stranger-marker-31337"))
    face_try(client, marked)

    def broken(image: bytes) -> None:
        raise RuntimeError("model broke")

    original, jarvis.face.embed = jarvis.face.embed, broken  # type: ignore[assignment]
    assert face_try(client, marked).status_code == 500
    jarvis.face.embed = original  # type: ignore[method-assign]
    id = start(client).json()["id"]
    sample(client, id, marked)
    client.delete(f"/api/enroll/{id}")
    for path in jarvis.tmp_path.rglob("*"):
        if path.is_file():
            assert b"marker-31337" not in path.read_bytes(), path
    for row in query(client, "SELECT embedding FROM profiles"):
        assert len(row["embedding"]) == faces.SIZE * 4
