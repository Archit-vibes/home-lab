"""Decode a recorded clip in memory to 16 kHz mono (contracts section 8). Nothing touches the disk."""

from __future__ import annotations

import io

import av
import numpy as np
import webrtcvad

from core.models import Audio

SAMPLE_RATE = 16_000
# What recorders use. A rate far below would turn a few bytes into gigabytes when resampled.
MIN_INPUT_RATE, MAX_INPUT_RATE = 8_000, 192_000
_FORMATS = {"audio/webm": "webm", "audio/mp4": "mp4"}
_VAD_MODE = 2  # 0-3: how readily a frame is taken for noise
_VAD_FRAME_MS = 30


class AudioError(Exception):
    """The bytes are not a clip that can be read."""


def container(mime: str) -> str | None:
    """The container format for a mime type, codec suffix allowed."""
    return _FORMATS.get(mime.split(";")[0].strip().lower())


class TooLong(AudioError):
    """The clip runs past `max_seconds`: decoding stopped there."""


def decode(data: bytes, mime: str, max_seconds: float | None = None) -> Audio:
    name = container(mime)
    if name is None:
        raise AudioError("unsupported audio type")
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
    frames: list[av.AudioFrame] = []
    limit = float("inf") if max_seconds is None else max_seconds
    seconds = 0.0
    try:
        with av.open(io.BytesIO(data), mode="r", format=name) as source:
            if not source.streams.audio:
                raise AudioError("no audio in the clip")
            for frame in source.decode(audio=0):
                # Both tests come before resampling, which is what allocates.
                if not MIN_INPUT_RATE <= frame.sample_rate <= MAX_INPUT_RATE:
                    raise AudioError("unsupported sample rate")
                seconds += frame.samples / frame.sample_rate
                if seconds > limit:
                    raise TooLong("the clip is too long")
                frames.extend(resampler.resample(frame))
        frames.extend(resampler.resample(None))
    except (av.FFmpegError, ValueError) as exc:
        raise AudioError("the clip could not be decoded") from exc
    if not frames:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate([np.asarray(frame.to_ndarray(), dtype=np.float32).reshape(-1) for frame in frames])


def speech_seconds(audio: Audio) -> float:
    """How much of the clip is speech: silence before, after and between words does not count."""
    detector = webrtcvad.Vad(_VAD_MODE)
    samples = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    size = SAMPLE_RATE * _VAD_FRAME_MS // 1000
    frames = (samples[at : at + size] for at in range(0, len(samples) - size + 1, size))
    return sum(detector.is_speech(frame.tobytes(), SAMPLE_RATE) for frame in frames) * _VAD_FRAME_MS / 1000
