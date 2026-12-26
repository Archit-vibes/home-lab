"""Speech to text with faster-whisper on the CPU."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from core.config import SttConfig
from core.context import SafeLogger
from core.models import Audio, ModelUnavailable

FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")


def folder(models_dir: Path, model: str) -> Path:
    return models_dir / f"faster-whisper-{model}"


class FasterWhisper:
    """Loaded on first use. Its methods block: call them on the model's own thread."""

    def __init__(self, models_dir: Path, config: SttConfig) -> None:
        self._folder = folder(models_dir, config.model)
        self._config = config
        self._model: Any = None

    def load(self) -> None:
        if self._model is not None:
            return
        if missing := [name for name in FILES if not (self._folder / name).is_file()]:
            raise ModelUnavailable(f"missing speech model files: {', '.join(missing)}")
        try:
            package = importlib.import_module("faster_whisper")
        except ImportError as exc:
            raise ModelUnavailable("faster-whisper is not installed") from exc
        self._model = package.WhisperModel(
            str(self._folder),
            device="cpu",
            compute_type=self._config.compute_type,
            cpu_threads=self._config.cpu_threads,
            local_files_only=True,
        )
        SafeLogger().info(
            "speech_to_text_loaded", cpu_threads=self._config.cpu_threads, beam_size=self._config.beam_size
        )

    def transcribe(self, audio: Audio, hints: list[str]) -> str:
        self.load()
        segments, _ = self._model.transcribe(
            audio,
            language=self._config.language,
            beam_size=self._config.beam_size,
            hotwords=", ".join(hints) or None,
            condition_on_previous_text=False,
            # Drops what is not speech before Whisper sees it: on noise it makes words up from the hints (R-099).
            vad_filter=True,
        )
        return "".join(segment.text for segment in segments).strip()
