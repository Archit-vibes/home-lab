"""Photos made to keep the face model busy, and the page's first request beside a slow photo (BS-38)."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.auth.models import SFace
from core.images import ImageError, jpeg_size
from core.models import Embedding
from tests.auth import jpegs
from tests.auth.conftest import App
from tests.auth.helpers import code, enrol_face, face_try, pin_try, sample, start
from tests.fakes import faces


@pytest.fixture
def enrolled(jarvis: App, client: TestClient) -> TestClient:
    """A stored face, locked again, and a face model that loads on first use like the real one."""
    pin_try(client)
    enrol_face(client, faces.photo("owner"))
    client.post("/api/auth/lock")
    jarvis.face.seen.clear()
    jarvis.face.load = lambda: None  # type: ignore[attr-defined]
    return client


@pytest.fixture(scope="module")
def bomb() -> bytes:
    """About 2 MB, as reported: the largest body the routes take."""
    data = jpegs.many_scans(75_000)
    assert 1_500_000 < len(data) <= 2_097_152
    return data


def test_a_many_scan_photo_is_refused_at_once_by_both_routes(jarvis: App, enrolled: TestClient, bomb: bytes) -> None:
    started = time.perf_counter()
    assert code(face_try(enrolled, bomb)) == (401, "no_match")
    pin_try(enrolled)
    id = start(enrolled).json()["id"]
    assert code(sample(enrolled, id, bomb)) == (400, "bad_request")
    assert jarvis.face.seen == []
    assert time.perf_counter() - started < 5


def test_the_model_refuses_it_before_decoding(tmp_path: Path, bomb: bytes) -> None:
    with pytest.raises(ImageError):  # no model files are there: nothing was asked of them
        SFace(tmp_path).embed(bomb)


@pytest.mark.parametrize("segment", [b"\xff\xfe\x00\x00", b"\xff\xfe\x00\x01", b"\xff\xfe\xff\xff"])
def test_a_broken_segment_length_is_refused_not_taken_as_the_end(segment: bytes) -> None:
    whole = jpegs.encode(64, 64)
    scan = whole.index(b"\xff\xda")
    with pytest.raises(ImageError):  # what follows it was never walked (BS-38)
        jpeg_size(whole[:scan] + segment + whole[scan:])


def test_a_sliver_is_refused_before_it_is_shrunk_to_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(SFace, "load", lambda self: (None, None))
    with pytest.raises(ImageError):
        SFace(tmp_path).embed(jpegs.encode(4000, 1, grey=True))


@pytest.fixture
def busy(jarvis: App, enrolled: TestClient) -> Iterator[TestClient]:
    """While the test runs, one photo is on the face model's thread and does not finish."""
    working, release = threading.Event(), threading.Event()
    embed = jarvis.face.embed

    def slow(image: bytes) -> Embedding:
        working.set()
        release.wait(20)
        return embed(image)

    jarvis.face.embed = slow  # type: ignore[method-assign]
    with ThreadPoolExecutor(1) as pool:
        photo = pool.submit(face_try, enrolled, faces.photo("stranger"))
        try:
            assert working.wait(5)
            yield enrolled
            assert not photo.done()  # everything above was answered while the photo was still being worked on
        finally:
            release.set()
        assert photo.result(10).status_code == 401


def test_status_and_the_pin_do_not_wait_behind_a_photo(busy: TestClient) -> None:
    started = time.perf_counter()
    assert busy.get("/api/auth/status").json()["methods"] == ["face", "pin"]
    assert pin_try(busy).status_code == 200
    assert busy.get("/api/auth/status").json()["unlocked"] is True
    assert time.perf_counter() - started < 5
