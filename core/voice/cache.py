"""Set lines kept as audio in `<data_dir>/audio` (contracts section 10). Only set lines are ever written here.

A file is named after everything that shapes the sound, so changed text or a changed voice gives a new one.
Its methods block.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from core.context import SafeLogger


class AudioCache:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._log = SafeLogger()

    def _path(self, engine: str, voice: str, pitch: float, sentence: str) -> Path:
        key = "|".join((engine, voice, str(pitch), sentence))
        return self._directory / f"{hashlib.sha256(key.encode('utf-8', 'replace')).hexdigest()}.wav"

    def has(self, engine: str, voice: str, pitch: float, sentence: str) -> bool:
        return self._path(engine, voice, pitch, sentence).is_file()

    def read(self, engine: str, voice: str, pitch: float, sentence: str) -> bytes | None:
        try:
            return self._path(engine, voice, pitch, sentence).read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:  # it is then synthesised live
            self._log.exception("audio_cache_unreadable", exc)
            return None

    def write(self, engine: str, voice: str, pitch: float, sentence: str, wav: bytes) -> None:
        path = self._path(engine, voice, pitch, sentence)
        part = path.with_suffix(".part")
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            part.write_bytes(wav)
            part.replace(path)  # never a half-written file under the real name
        except OSError as exc:  # the reply is still spoken
            self._log.exception("audio_cache_unwritable", exc)
