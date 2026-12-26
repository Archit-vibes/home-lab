"""The time and date in the configured time zone."""

from __future__ import annotations

from core.context import Context


async def time(ctx: Context) -> str:
    now = ctx.clock.now()
    return f"It's {now.hour % 12 or 12}:{now.minute:02d} {'am' if now.hour < 12 else 'pm'}."


async def date(ctx: Context) -> str:
    now = ctx.clock.now()
    return f"It's {now:%A}, {now.day} {now:%B} {now.year}."
