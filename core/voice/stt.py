"""Speech to text with faster-whisper on the CPU."""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from core.config import SttConfig
from core.context import SafeLogger
from core.models import Audio, ModelUnavailable

FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")


def folder(models_dir: Path, model: str) -> Path:
    return models_dir / f"faster-whisper-{model}"


def sentence(names: Sequence[str]) -> str:
    """The names as a sentence that ends in no name. Whisper takes the hint for words just said, so after a bare list
    it leaves the last name out of a clip that starts with it (AC-17)."""
    if len(names) == 1:
        return f"{names[0]} is a name."
    return f"{', '.join(names[:-1])} and {names[-1]} are names."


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
            hotwords=self._hint(hints),
            condition_on_previous_text=False,
            # Drops what is not speech before Whisper sees it: on noise it makes words up from the hints (R-099).
            vad_filter=True,
        )
        return "".join(segment.text for segment in segments).strip()

    def _hint(self, names: list[str]) -> str | None:
        """faster-whisper cuts a long hint off at the end, which would leave a bare list again. So the last names are
        left out instead, as many as it takes."""
        kept = list(dict.fromkeys(names))
        while kept:
            text = sentence(kept)
            tokens = self._model.hf_tokenizer.encode(f" {text}", add_special_tokens=False).ids
            if len(tokens) < self._model.max_length // 2:
                if len(kept) < len(set(names)):
                    SafeLogger().warning("speech_hint_cut", names=len(set(names)), hinted=len(kept))
                return text
            kept.pop()
        return None
