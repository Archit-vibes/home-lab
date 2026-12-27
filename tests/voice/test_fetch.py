"""The model download, from local files in place of the pinned URLs."""

import hashlib
import re
from pathlib import Path

import pytest

from core.voice.fetch import FILES, BadDownload, ModelFile, fetch, main
from core.voice.kokoro import MODEL, VOICES
from core.voice.stt import FILES as STT_FILES
from core.voice.synth import DEFAULT_VOICE


def source(tmp_path: Path, content: bytes = b"the model", claimed: bytes = b"the model") -> ModelFile:
    path = tmp_path / "source"
    path.write_bytes(content)
    return ModelFile("piper/model.onnx", path.as_uri(), hashlib.sha256(claimed).hexdigest())


def test_every_file_is_pinned_to_a_revision_and_a_hash() -> None:
    release = r"github\.com/[^ ]+/releases/download/model-files-v1\.0"  # assets cannot move unseen: SHA-256
    pinned = rf"^https://(huggingface\.co/[^ ]+/resolve/[0-9a-f]{{40}}|{release})/"
    for file in FILES:
        assert re.search(pinned, file.url)
        assert re.fullmatch(r"[0-9a-f]{64}", file.sha256)
        assert file.url.endswith(file.path.rsplit("/", 1)[1])
    wanted = {f"faster-whisper-base/{name}" for name in STT_FILES}
    wanted |= {f"piper/{DEFAULT_VOICE}.onnx", f"piper/{DEFAULT_VOICE}.onnx.json"}
    wanted |= {f"kokoro/{MODEL}", f"kokoro/{VOICES}"}  # the full-size model, no int8 one (R-089)
    assert {file.path for file in FILES} == wanted


def test_fetched_once_then_left_alone_and_mended_if_damaged(tmp_path: Path) -> None:
    models, file = tmp_path / "models", source(tmp_path)
    assert fetch(file, models) is True
    assert (models / file.path).read_bytes() == b"the model"
    assert fetch(file, models) is False
    (models / file.path).write_bytes(b"cut sh")
    assert fetch(file, models) is True


def test_a_wrong_download_is_removed(tmp_path: Path) -> None:
    models, file = tmp_path / "models", source(tmp_path, content=b"something else")
    with pytest.raises(BadDownload):
        fetch(file, models)
    assert list((models / "piper").iterdir()) == []


def test_main_reports_success_and_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = source(tmp_path)
    assert main(tmp_path / "models", [good]) == 0
    assert main(tmp_path / "models", [good]) == 0
    missing = ModelFile("piper/other", (tmp_path / "nothing").as_uri(), good.sha256)
    assert main(tmp_path / "models", [missing]) == 1
    out = capsys.readouterr()
    assert "fetched piper/model.onnx" in out.out and "present piper/model.onnx" in out.out
    assert "Could not fetch piper/other" in out.err
