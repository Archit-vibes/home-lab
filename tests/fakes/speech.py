"""Fakes for the speech models, and recorded clips made in memory."""

from __future__ import annotations

import io
import threading
from collections.abc import Callable, Sequence
from typing import Any, cast

import av
import numpy as np

from core import audio
from core.models import Audio, Models, ModelUnavailable

MIMES = {"audio/webm;codecs=opus": ("webm", "libopus"), "audio/mp4": ("mp4", "aac")}
RATE = 48_000


def voiced(seconds: float, rate: int = RATE) -> Audio:
    """A buzz with harmonics, which the speech detector takes for speech."""
    at = np.arange(int(rate * seconds)) / rate
    harmonics = [np.sin(2 * np.pi * pitch * at) / n for n, pitch in enumerate(range(150, 2000, 150), start=1)]
    return cast(Audio, (0.3 * np.sum(harmonics, axis=0)).astype(np.float32))


def encode(samples: Audio, mime: str, rate: int = RATE) -> bytes:
    """What a browser would record: webm/opus (Chrome) or mp4/AAC (Safari)."""
    container, codec = MIMES[mime]
    buffer = io.BytesIO()
    with av.open(buffer, mode="w", format=container) as output:
        stream = cast(av.AudioStream, output.add_stream(codec, rate=rate))
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="flt", layout="mono")
        frame.sample_rate = rate
        for packet in (*stream.encode(frame), *stream.encode(None)):
            output.mux(packet)
    return buffer.getvalue()


def recording(mime: str = "audio/mp4", speech: float = 1.5, silence: float = 0.0) -> bytes:
    """`speech` seconds of speech, then `silence` seconds of nothing."""
    quiet = np.zeros(int(RATE * silence), dtype=np.float32)
    return encode(np.concatenate([voiced(speech), quiet]).astype(np.float32), mime)


def speech_in(data: bytes, mime: str) -> float:
    return audio.speech_seconds(audio.decode(data, mime))


class FakeStt:
    """Gives the next of `texts` (the last one stays)."""

    def __init__(self, *texts: str) -> None:
        self.texts = list(texts) or [""]
        self.calls = 0
        self.hints: list[str] = []
        self.commands: Sequence[str] = ()
        self.things: Sequence[str] = ()
        self.started = threading.Event()
        self.error: Exception | None = None

    def transcribe(
        self, audio: Audio, hints: list[str], commands: Sequence[str] = (), things: Sequence[str] = ()
    ) -> str:
        self.calls += 1
        self.hints = hints
        self.commands = commands
        self.things = things
        self.started.set()
        if self.error:
            raise self.error
        return self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]


class FakeSynth:
    """A "WAV" that names what it speaks, so a frame can be told apart."""

    def __init__(self, before: Callable[[str], None] | None = None) -> None:
        self.said: list[tuple[str, str, float]] = []
        self._before = before
        self.fail = False
        self.missing = False

    def synthesize(self, text: str, voice: str, pitch: float) -> bytes:
        if self.missing:
            raise ModelUnavailable("no voice")
        if self.fail:
            raise RuntimeError("synthesis")
        if self._before:
            self._before(text)
        self.said.append((text, voice, pitch))
        return b"RIFF" + text.encode()


def models(stt: FakeStt | None, synth: FakeSynth | None = None, kokoro: FakeSynth | None = None) -> Models:
    none: Any = None
    return Models(
        stt=cast(Any, stt),
        speaker=none,
        face=none,
        synth={name: one for name, one in (("piper", synth), ("kokoro", kokoro)) if one},
    )
