"""Kokoro text-to-speech on the CPU: the full-size model only."""

from __future__ import annotations

import importlib
import io
import wave
from pathlib import Path
from typing import Any

import numpy as np

from core.models import ModelUnavailable
from core.voice.synth import THREADS

MODEL = "kokoro-v1.0.onnx"
VOICES = "voices-v1.0.bin"


class Kokoro:
    """Loaded on first use. Its methods block: call them on the model's own thread."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._loaded: Any = None

    def load(self) -> Any:
        if self._loaded is not None:
            return self._loaded
        model, voices = self._directory / MODEL, self._directory / VOICES
        if not model.is_file() or not voices.is_file():
            raise ModelUnavailable("missing Kokoro files")
        try:
            package = importlib.import_module("kokoro_onnx")
            onnxruntime = importlib.import_module("onnxruntime")
        except ImportError as exc:
            raise ModelUnavailable("kokoro-onnx is not installed") from exc
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = THREADS  # as for Piper
        session = onnxruntime.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
        self._loaded = package.Kokoro.from_session(session, str(voices))
        return self._loaded

    def synthesize(self, text: str, voice: str, pitch: float) -> bytes:
        """A WAV file. The pitch is raised as for Piper: spoken slower by `pitch`, then played that much faster."""
        samples, rate = self.load().create(text, voice=voice, speed=1.0 / pitch, lang="en-us")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(round(rate * pitch))
            output.writeframes((np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes())
        return buffer.getvalue()
