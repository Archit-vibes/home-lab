"""Sessions, kept in the database so they survive a restart. The token itself is never stored (section 14)."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from core.context import Clock, iso_utc
from core.db import Database

COOKIE = "jarvis_session"
COOKIE_SECONDS = 86_400  # the server alone decides how long a session lives


@dataclass(frozen=True)
class Session:
    id: str
    expires_at: datetime | None


def session_id(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


async def create(db: Database, clock: Clock, idle_minutes: int, device: str) -> str:
    """A new session's token. Sessions that have ended are removed on the way."""
    token = secrets.token_urlsafe(32)
    now = clock.utcnow()
    async with db.transaction() as tx:
        await tx.execute("DELETE FROM sessions WHERE expires_at <= ?", (iso_utc(now),))
        await tx.execute(
            "INSERT INTO sessions (id, device, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (session_id(token), device, iso_utc(now), iso_utc(now + timedelta(minutes=idle_minutes))),
        )
    return token


async def find(db: Database, clock: Clock, token: str) -> Session | None:
    """The live session of `token`. Never extends it."""
    row = await db.fetch_one(
        "SELECT id, expires_at FROM sessions WHERE id = ? AND expires_at > ?",
        (session_id(token), iso_utc(clock.utcnow())),
    )
    return Session(row["id"], datetime.fromisoformat(row["expires_at"])) if row else None


async def touch(db: Database, clock: Clock, id: str, idle_minutes: int) -> None:
    """Restart the idle time. One UPDATE that matches a live row only, so an ended session stays ended."""
    now = clock.utcnow()
    await db.execute(
        "UPDATE sessions SET expires_at = ? WHERE id = ? AND expires_at > ?",
        (iso_utc(now + timedelta(minutes=idle_minutes)), id, iso_utc(now)),
    )


async def end(db: Database, id: str) -> None:
    await db.execute("DELETE FROM sessions WHERE id = ?", (id,))
