"""Model interfaces and the threads they run on (contracts section 9)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt

Audio = npt.NDArray[np.float32]  # float32 mono 16 kHz
Embedding = npt.NDArray[np.float32]  # L2-normalised

_executors: dict[str, ThreadPoolExecutor] = {}


class SpeechToText(Protocol):
    def transcribe(
        self, audio: Audio, hints: list[str], commands: Sequence[str] = (), things: Sequence[str] = ()
    ) -> str: ...


class SpeakerModel(Protocol):
    model_id: str

    def embed(self, audio: Audio) -> Embedding: ...


class ModelUnavailable(Exception):
    """The model cannot be used here: its package or its files are missing."""


class FaceError(Exception):
    """The image holds no face, or more than one."""

    def __init__(self, faces: int) -> None:
        super().__init__(f"expected one face, found {faces}")
        self.faces = faces


class FaceModel(Protocol):
    model_id: str

    def embed(self, image: bytes) -> Embedding: ...


class Synthesiser(Protocol):
    def synthesize(self, text: str, voice: str, pitch: float) -> bytes: ...  # WAV


@dataclass(frozen=True)
class Models:
    stt: SpeechToText
    speaker: SpeakerModel
    face: FaceModel
    synth: Mapping[str, Synthesiser]  # "piper", "kokoro"


async def run[T](kind: str, fn: Callable[..., T], *args: object) -> T:
    """Run a blocking model call on the one thread kept for `kind`, so different models can overlap."""
    executor = _executors.get(kind)
    if executor is None:
        executor = _executors[kind] = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"model-{kind}")
    return await asyncio.get_running_loop().run_in_executor(executor, fn, *args)
