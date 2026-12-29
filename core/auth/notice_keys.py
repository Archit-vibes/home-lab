"""The long-lived key of a browser that has unlocked once: it receives due notices and nothing else (D-080).

Only its hash is stored, as a row of `settings`; setting a PIN removes them all.
"""

from __future__ import annotations

import secrets

from core.auth.sessions import session_id
from core.context import Clock, iso_utc
from core.db import Database

COOKIE = "jarvis_notice"
COOKIE_SECONDS = 366 * 86_400
PREFIX = "notice_key:"
MAX_KEYS = 50  # the oldest browsers are forgotten


async def valid(db: Database, token: str | None) -> bool:
    if not token:
        return False
    return await db.fetch_one("SELECT 1 FROM settings WHERE key = ?", (PREFIX + session_id(token),)) is not None


async def issue(db: Database, clock: Clock, current: str | None) -> str:
    """`current` when it still works, else a new key."""
    if current and await valid(db, current):
        return current
    token = secrets.token_urlsafe(32)
    async with db.transaction() as tx:
        await tx.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)", (PREFIX + session_id(token), iso_utc(clock.utcnow()))
        )
        await tx.execute(
            "DELETE FROM settings WHERE key LIKE 'notice\\_key:%' ESCAPE '\\' AND key NOT IN "
            "(SELECT key FROM settings WHERE key LIKE 'notice\\_key:%' ESCAPE '\\' "
            "ORDER BY value DESC, rowid DESC LIMIT ?)",
            (MAX_KEYS,),
        )
    return token
