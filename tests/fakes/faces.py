"""Stand-ins for the face and speaker models: the "picture" or clip says which numbers to give. No model is loaded."""

from __future__ import annotations

import hashlib

import numpy as np

from core.models import Audio, Embedding, FaceError, Models

SIZE = 16


def _vector(who: str) -> Embedding:
    """A different, fixed direction for every name."""
    seed = int.from_bytes(hashlib.sha256(who.encode()).digest()[:4])
    vector = np.random.default_rng(seed).standard_normal(SIZE).astype(np.float32)
    return (vector / np.linalg.norm(vector)).astype(np.float32)


def photo(who: str = "owner", *, width: int = 640, height: int = 480) -> bytes:
    """Bytes with a JPEG header of that size, followed by a name for the fake to read."""
    frame = b"\xff\xc0\x00\x11\x08" + height.to_bytes(2) + width.to_bytes(2) + bytes(10)
    return b"\xff\xd8" + frame + b"WHO:" + who.encode()


class FakeFace:
    """`photo("nobody")` has no face and `photo("two")` two; any other name is a face of its own."""

    model_id = "fake-face"

    def __init__(self) -> None:
        self.seen: list[int] = []  # the size of each image looked at

    def embed(self, image: bytes) -> Embedding:
        self.seen.append(len(image))
        who = image.split(b"WHO:")[-1].decode()
        if who in ("nobody", "two"):
            raise FaceError(0 if who == "nobody" else 2)
        return _vector(who)


class FakeSpeaker:
    model_id = "fake-speaker"

    def __init__(self, who: str = "owner") -> None:
        self.who = who
        self.heard: list[int] = []  # the length of each clip, in samples

    def embed(self, audio: Audio) -> Embedding:
        self.heard.append(len(audio))
        return _vector(self.who)


def models(face: FakeFace | None = None, speaker: FakeSpeaker | None = None) -> Models:
    return Models(stt=None, speaker=speaker or FakeSpeaker(), face=face or FakeFace(), synth={})  # type: ignore[arg-type]
