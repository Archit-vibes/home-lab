"""`python -m core.voice.fetch`: download the speech models into `models_dir`, pinned and checked by SHA-256.

Run once. After that, voice needs no network. Licences: docs/decisions.md.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from core.config import load_settings
from core.voice.kokoro import MODEL, VOICES
from core.voice.stt import folder

TIMEOUT_S = 60  # without any data
_WHISPER = "https://huggingface.co/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"
_PIPER = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_US/amy/medium"
)
_KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"


@dataclass(frozen=True)
class ModelFile:
    path: str  # under models_dir
    url: str
    sha256: str


def _whisper(name: str, sha256: str) -> ModelFile:
    return ModelFile(f"{folder(Path(), 'base').name}/{name}", f"{_WHISPER}/{name}", sha256)


def _piper(name: str, sha256: str) -> ModelFile:
    return ModelFile(f"piper/{name}", f"{_PIPER}/{name}", sha256)


def _kokoro(name: str, sha256: str) -> ModelFile:
    return ModelFile(f"kokoro/{name}", f"{_KOKORO}/{name}", sha256)


FILES = (
    _whisper("config.json", "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a"),
    _whisper("model.bin", "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9"),
    _whisper("tokenizer.json", "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    _whisper("vocabulary.txt", "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
    _piper("en_US-amy-medium.onnx", "cf9ccdec59f05adee47173f6fb4d89e8b0c5f30c178748d2572fe4efd1d2724c"),
    _piper("en_US-amy-medium.onnx.json", "27490c2197e3e7b566b051fc0b1dae21200e72b44c209731419effdbbe0789e5"),
    _kokoro(MODEL, "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"),  # full size, never int8 (R-089)
    _kokoro(VOICES, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
)


class BadDownload(Exception):
    """What arrived is not the pinned file."""


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def fetch(file: ModelFile, models_dir: Path) -> bool:
    """False when the right file is already there. A wrong download is removed and raises `BadDownload`."""
    target = models_dir / file.path
    if target.is_file() and _digest(target) == file.sha256:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f"{target.name}.part")
    try:
        with urllib.request.urlopen(file.url, timeout=TIMEOUT_S) as response, part.open("wb") as output:
            while block := response.read(1 << 20):
                output.write(block)
        if _digest(part) != file.sha256:
            raise BadDownload(f"{file.path}: the SHA-256 does not match")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return True


def main(models_dir: Path | None = None, files: Sequence[ModelFile] = FILES) -> int:
    models_dir = models_dir or Path(load_settings().config.models_dir)
    for file in files:
        try:
            fetched = fetch(file, models_dir)
        except (OSError, BadDownload) as exc:
            print(f"Could not fetch {file.path}: {exc}", file=sys.stderr)
            return 1
        print(f"{'fetched' if fetched else 'present'} {file.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
