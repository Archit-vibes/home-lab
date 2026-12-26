"""`python -m core.auth.fetch`: the face models, from a pinned commit, checked by SHA-256 (section 9)."""

from __future__ import annotations

import hashlib
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx

from core.config import load_settings

BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/"
FOLDER = "face"  # under `models_dir`


@dataclass(frozen=True)
class ModelFile:
    folder: str
    name: str
    size: int
    sha256: str


DETECTOR = ModelFile(
    "face_detection_yunet",
    "face_detection_yunet_2023mar.onnx",
    232_589,
    "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
)
RECOGNIZER = ModelFile(
    "face_recognition_sface",
    "face_recognition_sface_2021dec.onnx",
    38_696_353,
    "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
)
FILES = (DETECTOR, RECOGNIZER)


class FetchError(Exception):
    pass


def _is_right(path: Path, file: ModelFile) -> bool:
    if not path.is_file() or path.stat().st_size != file.size:
        return False
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() == file.sha256


def fetch(
    models_dir: Path, files: Sequence[ModelFile] = FILES, transport: httpx.BaseTransport | None = None
) -> list[Path]:
    """Download what is missing or wrong. A file only appears under its name once its hash is right."""
    folder = models_dir / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    with httpx.Client(follow_redirects=True, timeout=60, transport=transport) as client:
        for file in files:
            path = folder / file.name
            paths.append(path)
            if _is_right(path, file):
                continue
            part = path.with_suffix(".part")
            try:
                with client.stream("GET", f"{BASE}{file.folder}/{file.name}") as response:
                    response.raise_for_status()
                    received = 0
                    with part.open("wb") as handle:
                        for chunk in response.iter_bytes():
                            received += len(chunk)
                            if received > file.size:
                                raise FetchError(f"{file.name}: larger than expected")
                            handle.write(chunk)
                if not _is_right(part, file):
                    raise FetchError(f"{file.name}: the file does not have the expected hash")
                part.replace(path)
            except httpx.HTTPError as exc:
                raise FetchError(f"{file.name}: download failed ({type(exc).__name__})") from exc
            finally:
                part.unlink(missing_ok=True)
    return paths


def main() -> int:
    try:
        fetch(Path(load_settings().config.models_dir))
    except (FetchError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("The face models are in place.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
