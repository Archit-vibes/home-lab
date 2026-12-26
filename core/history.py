"""Writing the history table."""

from __future__ import annotations

from typing import Literal

from core.context import Clock, iso_utc
from core.db import Database

Source = Literal["typed", "voice", "event"]


async def add(
    db: Database, clock: Clock, *, heard: str | None, action: str | None, result: str, status: str, source: Source
) -> None:
    await db.execute(
        "INSERT INTO history (heard_text, action, result, status, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (heard, action, result, status, source, iso_utc(clock.utcnow())),
    )
