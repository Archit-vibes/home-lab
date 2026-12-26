"""Writing the history table."""

from __future__ import annotations

from typing import Literal

from core.context import Clock, SafeLogger, iso_utc
from core.db import Database
from core.text import encodable

Source = Literal["typed", "voice", "event"]


async def add(
    db: Database, clock: Clock, *, heard: str | None, action: str | None, result: str, status: str, source: Source
) -> None:
    """Never raises: what was done is done, and a caller told otherwise would repeat it. A failure is logged."""
    heard = None if heard is None else encodable(heard)
    try:
        await db.execute(
            "INSERT INTO history (heard_text, action, result, status, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (heard, action, encodable(result), status, source, iso_utc(clock.utcnow())),
        )
    except Exception as exc:
        SafeLogger().exception("history_failed", exc, action=action, status=status)
