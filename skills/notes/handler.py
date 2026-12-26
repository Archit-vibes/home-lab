"""Notes: stored exactly as said."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.context import Context, iso_utc
from core.skills.api import Reply

DEFAULT_READ_COUNT = 5
MAX_READ_COUNT = 100
SAVED = "Noted."
NONE_YET = "You have no notes."


def check_config(config: Mapping[str, Any]) -> str | None:
    count = config.get("read_count", DEFAULT_READ_COUNT)
    if type(count) is int and 0 < count <= MAX_READ_COUNT:  # `true` is not a count
        return None
    return f"read_count must be a whole number from 1 to {MAX_READ_COUNT}."


async def add(ctx: Context, text: str) -> Reply:
    await ctx.db.execute("INSERT INTO notes (text, created_at) VALUES (?, ?)", (text, iso_utc(ctx.clock.utcnow())))
    return Reply(SAVED, fixed=True)


async def read_latest(ctx: Context) -> str | Reply:
    row = await ctx.db.fetch_one("SELECT text FROM notes ORDER BY id DESC LIMIT 1")
    return f"Your last note: {row['text']}" if row else Reply(NONE_YET, fixed=True)


async def read_recent(ctx: Context) -> str | Reply:
    """The newest few, newest first, and how many there are (D-019)."""
    count = ctx.config.get("read_count", DEFAULT_READ_COUNT)
    rows = await ctx.db.fetch_all("SELECT text FROM notes ORDER BY id DESC LIMIT ?", (count,))
    if not rows:
        return Reply(NONE_YET, fixed=True)
    total = await ctx.db.fetch_one("SELECT count(*) AS total FROM notes")
    assert total is not None  # count(*) always gives a row
    heading = f"You have {total['total']} {'note' if total['total'] == 1 else 'notes'}."
    if total["total"] > len(rows):
        heading += f" The newest {len(rows)} are:"
    return "\n".join([heading, *(row["text"] for row in rows)])


async def fixed_lines(ctx: Context) -> list[str]:
    return [SAVED, NONE_YET]
