"""Clips are made here in memory, so no audio file is needed or written."""

import io
from typing import cast

import av
import numpy as np
import pytest

from core.audio import AudioError, TooLong, decode

CONTAINERS = [("webm", "libopus", "audio/webm;codecs=opus"), ("mp4", "aac", "audio/mp4")]


def clip(container: str, codec: str, seconds: float = 1.0, rate: int = 48_000) -> bytes:
    buffer = io.BytesIO()
    with av.open(buffer, mode="w", format=container) as output:
        stream = cast(av.AudioStream, output.add_stream(codec, rate=rate))
        samples = (0.3 * np.sin(np.arange(int(rate * seconds)) * 0.06)).astype(np.float32)
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="flt", layout="mono")
        frame.sample_rate = rate
        for packet in (*stream.encode(frame), *stream.encode(None)):
            output.mux(packet)
    return buffer.getvalue()


@pytest.mark.parametrize(("container", "codec", "mime"), CONTAINERS)
def test_decodes_to_16_khz_mono(container: str, codec: str, mime: str) -> None:
    audio = decode(clip(container, codec), mime)
    assert audio.dtype == np.float32 and audio.ndim == 1
    assert abs(len(audio) - 16_000) < 1_600
    assert 0.1 < np.abs(audio).max() <= 1.0


@pytest.mark.parametrize(
    ("data", "mime"),
    [(b"", "audio/webm"), (b"not audio" * 100, "audio/webm"), (b"not audio" * 100, "audio/mp4"), (b"x", "text/plain")],
)
def test_bad_clips(data: bytes, mime: str) -> None:
    with pytest.raises(AudioError):
        decode(data, mime)


@pytest.mark.parametrize(("container", "codec", "mime"), CONTAINERS)
def test_decoding_stops_past_the_limit(container: str, codec: str, mime: str) -> None:
    data = clip(container, codec, seconds=3)
    with pytest.raises(TooLong):
        decode(data, mime, max_seconds=1)
    assert len(decode(data, mime, max_seconds=4)) > 40_000
