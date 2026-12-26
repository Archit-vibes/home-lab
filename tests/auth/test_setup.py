"""Model loading, fetching and the config bounds."""

from __future__ import annotations

import hashlib
import inspect
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from core import auth, images
from core.auth import fetch, models
from core.auth.models import Resemblyzer, SFace
from core.config import Config
from core.models import ModelUnavailable
from tests.fakes import faces
from tests.fakes.app import settings_for

CONTENT = b"model bytes"
FILE = fetch.ModelFile("some_folder", "some.onnx", len(CONTENT), hashlib.sha256(CONTENT).hexdigest())


def served(content: bytes, status: int = 200) -> tuple[httpx.MockTransport, list[str]]:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(status, content=content)

    return httpx.MockTransport(answer), asked


def test_a_file_is_fetched_once_from_the_pinned_commit(tmp_path: Path) -> None:
    transport, asked = served(CONTENT)
    [path] = fetch.fetch(tmp_path, [FILE], transport)
    assert (path, path.read_bytes()) == (tmp_path / "face" / "some.onnx", CONTENT)
    fetch.fetch(tmp_path, [FILE], transport)
    assert asked == [f"{fetch.BASE}some_folder/some.onnx"]
    assert "48b10fa505aeb51fbd127fc60a5c660040e823b7" in asked[0]


@pytest.mark.parametrize(
    ("content", "status"), [(b"model bytez", 200), (b"short", 200), (CONTENT * 2, 200), (b"", 404)]
)
def test_a_wrong_download_leaves_nothing(tmp_path: Path, content: bytes, status: int) -> None:
    with pytest.raises(fetch.FetchError):
        fetch.fetch(tmp_path, [FILE], served(content, status)[0])
    assert list((tmp_path / "face").iterdir()) == []


def test_a_damaged_file_is_fetched_again(tmp_path: Path) -> None:
    (tmp_path / "face").mkdir()
    (tmp_path / "face" / "some.onnx").write_bytes(b"damaged....")
    [path] = fetch.fetch(tmp_path, [FILE], served(CONTENT)[0])
    assert path.read_bytes() == CONTENT


def test_missing_model_files_are_unavailable_not_a_crash(tmp_path: Path) -> None:
    model = SFace(tmp_path)
    with pytest.raises(ModelUnavailable):
        model.embed(faces.photo())
    with pytest.raises(images.ImageError):  # refused from the header, before any model is wanted
        model.embed(faces.photo(width=5000, height=5000))
    config = Config(models_dir=str(tmp_path))
    speaker, face = auth.load_models(settings_for(tmp_path, config=config))
    assert (speaker.model_id, face.model_id) == ("resemblyzer-0.1.4", "sface_2021dec")


def test_the_speaker_model_without_its_packages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(__import__("sys").modules, "resemblyzer", None)
    with pytest.raises(ModelUnavailable):
        Resemblyzer().load()


@pytest.mark.parametrize(
    "section",
    [{"face": {"min_photos": 6, "max_photos": 5}}, {"voice_enrol": {"min_clips": 21}}],
)
def test_a_minimum_above_its_maximum_is_refused(section: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="above"):
        Config.model_validate(section)


def test_equal_minimum_and_maximum_are_fine() -> None:
    Config.model_validate({"face": {"min_photos": 5, "max_photos": 5}})


def test_other_weights_are_never_unpickled(tmp_path: Path) -> None:
    (tmp_path / "pretrained.pt").write_bytes(b"not the pinned file")

    def unreachable(*args: object, **kwargs: object) -> None:
        raise AssertionError("loaded")

    encoder = type("Encoder", (), {})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(inspect, "getfile", lambda _: str(tmp_path / "voice_encoder.py"))
        with pytest.raises(ModelUnavailable):
            models._encoder(SimpleNamespace(load=unreachable), encoder)


@pytest.mark.parametrize("fails", [False, True])
def test_torch_load_is_put_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: bool) -> None:
    (tmp_path / "pretrained.pt").write_bytes(b"weights")
    monkeypatch.setattr(models, "SPEAKER_WEIGHTS_SHA256", hashlib.sha256(b"weights").hexdigest())
    monkeypatch.setattr(inspect, "getfile", lambda _: str(tmp_path / "voice_encoder.py"))
    told: list[object] = []

    def load(path: str, weights_only: bool = True) -> None:
        told.append(weights_only)

    torch = SimpleNamespace(load=load)

    def encoder(device: str, verbose: bool, weights_fpath: Path) -> str:
        torch.load(str(weights_fpath))
        if fails:
            raise RuntimeError("broken")
        return device

    if fails:
        with pytest.raises(RuntimeError):
            models._encoder(torch, encoder)
    else:
        assert models._encoder(torch, encoder) == "cpu"
    assert told == [False] and torch.load is load
