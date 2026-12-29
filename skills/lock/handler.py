"""Lock by command. The session is ended by core, which alone knows it."""

from __future__ import annotations

from core.context import Context
from core.skills.api import Reply

LOCKED = "Locked."


async def lock(ctx: Context) -> Reply:
    return Reply(LOCKED, fixed=True)


async def fixed_lines(ctx: Context) -> list[str]:
    return [LOCKED]
