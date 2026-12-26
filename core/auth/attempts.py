"""Counting PIN and face tries. The counts are in the database, so a restart does not reset them (R-074, BS-01)."""

from __future__ import annotations

from datetime import timedelta
from typing import Literal

from core.context import Clock, iso_utc
from core.db import Database

Kind = Literal["pin", "face"]
_UPSERT = "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value"


async def take(db: Database, clock: Clock, kind: Kind, max_attempts: int, lock_minutes: int) -> bool:
    """Count one try before it is checked. False when locked: then nothing may be checked.

    The try that reaches `max_attempts` sets the lock and is still checked. A lock that has passed starts again.
    """
    failed_key, until_key = f"{kind}_failed", f"{kind}_locked_until"
    now = clock.utcnow()
    async with db.transaction() as tx:
        until = await tx.fetch_one("SELECT value FROM settings WHERE key = ?", (until_key,))
        if until and until["value"] > iso_utc(now):
            return False
        row = await tx.fetch_one("SELECT value FROM settings WHERE key = ?", (failed_key,))
        failed = 1 if until else (int(row["value"]) if row else 0) + 1
        await tx.execute(_UPSERT, (failed_key, str(failed)))
        await tx.execute("DELETE FROM settings WHERE key = ?", (until_key,))
        if failed >= max_attempts:
            await tx.execute(_UPSERT, (until_key, iso_utc(now + timedelta(minutes=lock_minutes))))
    return True


async def clear(db: Database, kind: Kind) -> None:
    """After a success."""
    await db.execute("DELETE FROM settings WHERE key IN (?, ?)", (f"{kind}_failed", f"{kind}_locked_until"))
