"""Stored face and voice numbers, and the comparisons (section 9). Only embeddings are ever kept (R-150)."""

from __future__ import annotations

import numpy as np

from core.auth.models import normalised
from core.db import Database
from core.models import Embedding


async def load(db: Database, kind: str, model_id: str) -> list[Embedding]:
    """Those made by the current model; others are ignored (enrol again)."""
    rows = await db.fetch_all("SELECT embedding FROM profiles WHERE kind = ? AND model = ?", (kind, model_id))
    return [np.frombuffer(row["embedding"], dtype="<f4").astype(np.float32) for row in rows]


def face_score(found: Embedding, stored: list[Embedding]) -> float:
    """The closest of the stored faces."""
    return max(_cosine(found, one) for one in stored)


def voice_score(found: Embedding, stored: list[Embedding]) -> float:
    """Against the mean of the stored voices."""
    return _cosine(found, np.mean(np.stack(stored), axis=0, dtype=np.float32))


def _cosine(one: Embedding, other: Embedding) -> float:
    if one.shape != other.shape:
        return -1.0
    return float(np.dot(normalised(one), normalised(other)))
