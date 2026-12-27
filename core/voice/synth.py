"""Piper text-to-speech on the CPU."""

from __future__ import annotations

import importlib
import io
import json
import wave
from pathlib import Path
from typing import Any

from core.models import ModelUnavailable

DEFAULT_VOICE = "en_US-amy-medium"
# The app has four cores. Set, because when it is left to itself onnxruntime also pins its threads to cores, which a
# container limited to some of them refuses, with a line of errors each time.
THREADS = 4


class Piper:
    """Voices are loaded on first use. Its methods block: call them on the model's own thread."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._voices: dict[str, Any] = {}

    def load_default(self) -> None:
        self._load(DEFAULT_VOICE)

    def _load(self, voice: str) -> Any:
        if voice in self._voices:
            return self._voices[voice]
        model = self._directory / f"{voice}.onnx"
        if not model.is_file() or not model.with_name(f"{model.name}.json").is_file():
            raise ModelUnavailable(f"missing voice files for {voice}")
        try:
            package = importlib.import_module("piper_tts")
            onnxruntime = importlib.import_module("onnxruntime")
        except ImportError as exc:
            raise ModelUnavailable("piper-tts is not installed") from exc
        # As `PiperVoice.load` does it, which takes no session options.
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = THREADS
        config = json.loads(model.with_name(f"{model.name}.json").read_text(encoding="utf-8"))
        loaded = self._voices[voice] = package.PiperVoice(
            session=onnxruntime.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"]),
            config=package.PiperConfig.from_dict(config),
        )
        return loaded

    def synthesize(self, text: str, voice: str, pitch: float) -> bytes:
        """A WAV file. Piper has no pitch setting: it speaks slower by `pitch` and is then played that much faster."""
        loaded = self._load(voice)
        config = None
        if pitch != 1.0:
            config = importlib.import_module("piper_tts").SynthesisConfig(
                length_scale=loaded.config.length_scale * pitch
            )
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(round(loaded.config.sample_rate * pitch))
            for chunk in loaded.synthesize(text, syn_config=config):
                output.writeframes(chunk.audio_int16_bytes)
        return buffer.getvalue()
