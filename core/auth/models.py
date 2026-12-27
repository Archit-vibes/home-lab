"""The face and speaker models (section 9). Each loads on first use; packages are imported inside."""

from __future__ import annotations

import hashlib
import inspect
import threading
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np

from core import images
from core.auth import fetch
from core.models import Audio, Embedding, FaceError, ModelUnavailable

FACE_MODEL_ID = "sface_2021dec"
SPEAKER_MODEL_ID = "resemblyzer-0.1.4"
# `resemblyzer/pretrained.pt` of the pinned wheel.
SPEAKER_WEIGHTS_SHA256 = "39373b86598fa3da9fcddee6142382efe09777e8d37dc9c0561f41f0070f134e"
# YuNet finds faces of about 10 to 300 pixels, so a large photo is shrunk first; a face that fills it is looked for
# again in a smaller copy.
_DETECT_SIDES = (640, 320)
_SCORE, _NMS, _TOP_K = 0.9, 0.3, 5000


def normalised(vector: np.ndarray) -> Embedding:
    flat = np.asarray(vector, dtype=np.float32).reshape(-1)
    length = float(np.linalg.norm(flat))
    if not np.isfinite(length) or length == 0:
        raise ValueError("the model gave no usable numbers")
    return (flat / length).astype(np.float32)


class SFace:
    """OpenCV YuNet finds the face, SFace aligns it and describes it."""

    model_id = FACE_MODEL_ID

    def __init__(self, models_dir: Path) -> None:
        self._folder = models_dir / fetch.FOLDER
        self._models: tuple[Any, Any] | None = None
        self._loading = threading.Lock()

    def load(self) -> tuple[Any, Any]:
        with self._loading:
            if self._models:
                return self._models
            detector = self._folder / fetch.DETECTOR.name
            recognizer = self._folder / fetch.RECOGNIZER.name
            if not (detector.is_file() and recognizer.is_file()):
                raise ModelUnavailable("the face model files are missing: python -m core.auth.fetch")
            try:
                import cv2

                self._models = (
                    cv2.FaceDetectorYN.create(str(detector), "", (320, 320), _SCORE, _NMS, _TOP_K),
                    cv2.FaceRecognizerSF.create(str(recognizer), ""),
                )
            except ImportError as exc:
                raise ModelUnavailable("OpenCV is not installed") from exc
            except cv2.error as exc:
                raise ModelUnavailable("the face model files cannot be read") from exc
            return self._models

    def embed(self, image: bytes) -> Embedding:
        """Raises `images.ImageError` for what may not or cannot be decoded, `FaceError` for 0 or 2+ faces."""
        images.jpeg_size(image)  # before any decoding
        detector, recognizer = self.load()
        import cv2

        try:
            picture = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_COLOR)
        except cv2.error as exc:
            raise images.ImageError("the image cannot be read") from exc
        if picture is None:
            raise images.ImageError("the image cannot be read")
        # A sliver has no face in it, and shrinking it would leave a side of 0 pixels (BS-40).
        if min(picture.shape[:2]) * min(_DETECT_SIDES) < max(picture.shape[:2]):
            raise images.ImageError("the image is too narrow to hold a face")
        for side in _DETECT_SIDES:
            scale = min(1.0, side / max(picture.shape[:2]))
            small = (
                picture if scale == 1.0 else cv2.resize(picture, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            )
            detector.setInputSize((small.shape[1], small.shape[0]))
            _, faces = detector.detect(small)
            if faces is not None and len(faces):
                if len(faces) > 1:
                    raise FaceError(len(faces))
                return normalised(recognizer.feature(recognizer.alignCrop(small, faces[0])).copy())
        raise FaceError(0)


def _encoder(torch: Any, encoder: Any) -> Any:
    """The wheel's weights are in PyTorch's pre-1.6 format, which `torch.load` now refuses to read unless it is told
    that the file is trusted. So it is checked by its hash first, and only this one load is told."""
    weights = Path(inspect.getfile(encoder)).with_name("pretrained.pt")
    with weights.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != SPEAKER_WEIGHTS_SHA256:
            raise ModelUnavailable("the speaker model's weights are not the expected file")
    load = torch.load
    torch.load = partial(load, weights_only=False)
    try:
        return encoder("cpu", verbose=False, weights_fpath=weights)
    finally:
        torch.load = load


class Resemblyzer:
    """The speaker encoder, with the weights that come in its wheel."""

    model_id = SPEAKER_MODEL_ID

    def __init__(self) -> None:
        self._loaded: tuple[Any, Any] | None = None
        self._loading = threading.Lock()

    def load(self) -> tuple[Any, Any]:
        with self._loading:
            if self._loaded:
                return self._loaded
            try:
                import torch  # type: ignore[import-not-found]  # in the image only
                from resemblyzer import VoiceEncoder, preprocess_wav  # type: ignore[import-not-found]
            except ImportError as exc:
                raise ModelUnavailable("the speaker model packages are not installed") from exc
            torch.set_num_threads(1)
            self._loaded = (_encoder(torch, VoiceEncoder), preprocess_wav)
            return self._loaded

    def embed(self, audio: Audio) -> Embedding:
        """Raises `ValueError` when no speech is left to describe."""
        encoder, preprocess = self.load()
        if not np.any(audio):
            raise ValueError("the clip is silent")
        wav = preprocess(np.array(audio, dtype=np.float32))
        if not len(wav):
            raise ValueError("there is no speech in the clip")
        return normalised(encoder.embed_utterance(wav))
