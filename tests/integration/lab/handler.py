"""A skill for the integration tests. It records each step, and can wait at a gate that the test opens."""

from __future__ import annotations

import asyncio
from pathlib import Path

from core.context import Context, ServiceOffline, ServiceTimeout
from core.skills.api import SkillError

RECORD = "INSERT INTO lab_runs (name, stage) VALUES (?, ?)"


async def _gate(ctx: Context, name: str) -> None:
    gates = Path(ctx.config["gates"])
    (gates / f"{name}.reached").touch()
    while not (gates / f"{name}.open").exists():  # noqa: ASYNC110 - the test that opens it is another process
        await asyncio.sleep(0.01)


async def slow(ctx: Context, name: str) -> str:
    await ctx.db.execute(RECORD, (name, "began"))
    await _gate(ctx, name)
    await ctx.db.execute(RECORD, (name, "ended"))
    return f"{name} is done."


async def halves(ctx: Context, name: str) -> str:
    async with ctx.db.transaction() as transaction:
        await transaction.execute(RECORD, (name, "first half"))
        await _gate(ctx, name)
        await transaction.execute(RECORD, (name, "second half"))
    return f"{name} is whole."


async def launch(ctx: Context, name: str) -> str:
    await ctx.db.execute(RECORD, (name, "launched"))
    return f"{name} launched."


async def confirm_ponder(ctx: Context, name: str) -> str:
    await _gate(ctx, name)
    return f"Really {name}?"


async def ponder(ctx: Context, name: str) -> str:
    await ctx.db.execute(RECORD, (name, "pondered"))
    return "Pondered."


async def fetch(ctx: Context, name: str) -> str:
    try:
        response = await ctx.http.request("GET", f"{ctx.config['service']}/{name}")
    except ServiceTimeout as exc:
        raise SkillError("The service is not responding.") from exc
    except ServiceOffline as exc:
        raise SkillError("The service is offline.") from exc
    if response.status_code != 200:
        raise SkillError(f"The service answered {response.status_code}.")
    return str(response.json()["text"])


async def crash(ctx: Context, text: str) -> str:
    raise RuntimeError(text)


async def impatient(ctx: Context, name: str) -> str:
    """Gives up on a transaction at once, as a skill with a time limit of its own may."""
    try:
        async with asyncio.timeout(0), ctx.db.transaction() as transaction:
            await transaction.execute(RECORD, (name, "in time"))
    except TimeoutError:
        return "Gave up."
    return "In time."


async def who(ctx: Context) -> str:
    return f"{ctx.personality.name} answers."
