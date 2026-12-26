"""Decode a recorded clip in memory to 16 kHz mono (contracts section 8). Nothing touches the disk."""

from __future__ import annotations

import io

import av
import numpy as np

from core.models import Audio

SAMPLE_RATE = 16_000
_FORMATS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/wav": "wav"}


class AudioError(Exception):
    """The bytes are not a clip that can be read."""


def container(mime: str) -> str | None:
    """The container format for a mime type, codec suffix allowed."""
    return _FORMATS.get(mime.split(";")[0].strip().lower())


def decode(data: bytes, mime: str) -> Audio:
    name = container(mime)
    if name is None:
        raise AudioError("unsupported audio type")
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
    frames: list[av.AudioFrame] = []
    try:
        with av.open(io.BytesIO(data), mode="r", format=name) as source:
            if not source.streams.audio:
                raise AudioError("no audio in the clip")
            for frame in source.decode(audio=0):
                frames.extend(resampler.resample(frame))
        frames.extend(resampler.resample(None))
    except (av.FFmpegError, ValueError) as exc:
        raise AudioError("the clip could not be decoded") from exc
    if not frames:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate([np.asarray(frame.to_ndarray(), dtype=np.float32).reshape(-1) for frame in frames])
