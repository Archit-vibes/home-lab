"""How busy the machine is, in one reply."""

from __future__ import annotations

import asyncio

from core.context import Context
from core.dashboard.stats import Usage, read

_GB = 1024**3


def _amount(usage: Usage) -> str:
    return f"{usage.used_bytes / _GB:.1f} of {usage.total_bytes / _GB:.1f} GB"


async def status(ctx: Context) -> str:
    stats = await asyncio.to_thread(read, ctx.settings.data_dir)
    return (
        f"CPU is at {stats.cpu_percent:.0f} percent. Memory used is {_amount(stats.memory)}. "
        f"Disk used is {_amount(stats.disk)}."
    )
