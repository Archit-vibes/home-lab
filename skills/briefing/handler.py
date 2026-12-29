"""The briefing: the date, today's events and unread mail, as counts only. Never a title, sender or subject."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Mapping
from datetime import datetime
from typing import Any

from core.context import Context
from core.skills.api import Reply
from integrations.google.client import Google, GoogleError, NotSignedIn
from integrations.google.events import events_on
from integrations.google.mail import unread

SUMMARY = "Briefing."
FROM_HOUR, TO_HOUR = 4, 12  # when the first unlock of a day gets it by itself
WAIT_S = 8.0  # the rest is not held back longer than this for Google


def check_config(config: Mapping[str, Any]) -> str | None:
    return None if isinstance(config.get("auto", True), bool) else "auto must be true or false."


async def claim_today(ctx: Context) -> bool:
    """True once a day, for the first to ask in the morning, on any device and across restarts."""
    now = ctx.clock.now()
    if not ctx.config.get("auto", True) or not FROM_HOUR <= now.hour < TO_HOUR:
        return False
    day = now.date().isoformat()
    async with ctx.db.transaction() as tx:
        if await tx.fetch_one("SELECT 1 FROM briefing_days WHERE day = ?", (day,)):
            return False
        await tx.execute("INSERT INTO briefing_days (day) VALUES (?)", (day,))
    return True


def _greeting(now: datetime) -> str:
    if FROM_HOUR <= now.hour < TO_HOUR:
        return "Good morning."
    return "Good afternoon." if TO_HOUR <= now.hour < 17 else "Good evening."


def _counted(count: int, noun: str) -> str:
    return f"{count or 'no'} {noun}{'' if count == 1 else 's'}"


async def _events(ctx: Context, google: Google, now: datetime) -> str:
    calendar = ctx.settings.config.skills.get("calendar", {}).get("calendar_id", "primary")
    found = await events_on(google, calendar, now.date(), ctx.clock.zone)
    line = f"You have {_counted(len(found.events) + found.unreadable, 'event')} today"
    first = next((event.start for event in found.events if event.start and event.start >= now), None)
    if first:
        minutes = f":{first.minute:02}" if first.minute else ""
        line += f", the first at {first.hour % 12 or 12}{minutes} {'am' if first.hour < 12 else 'pm'}"
    return f"{line}."


async def _mail(google: Google) -> str:
    total = (await unread(google, 1)).total
    return f"You have {_counted(total, 'unread email')}."


async def _part(ctx: Context, work: Awaitable[str]) -> str | GoogleError:
    try:
        return await asyncio.wait_for(work, WAIT_S)
    except Exception as exc:  # whatever Google does, the rest is still said
        ctx.log.warning("google_failed", skill="briefing", error_type=type(exc).__name__)
        return exc if isinstance(exc, GoogleError) else GoogleError("")


async def compose(ctx: Context) -> str:
    now = ctx.clock.now()
    google = Google(ctx.http, ctx.settings, ctx.clock)
    lines = [_greeting(now), f"It's {now:%A}, {now.day} {now:%B}."]
    events, mail = await asyncio.gather(_part(ctx, _events(ctx, google, now)), _part(ctx, _mail(google)))
    missing = []
    for name, found in (("calendar", events), ("email", mail)):
        if isinstance(found, str):
            lines.append(found)
        else:
            missing.append((name, found))
    if missing:
        signed_out = any(isinstance(error, NotSignedIn) for _, error in missing)
        why = "Google is not signed in" if signed_out else "Google did not answer"
        lines.append(f"I couldn't check your {' or '.join(name for name, _ in missing)}: {why}.")
    return " ".join(lines)


async def give(ctx: Context) -> Reply:
    return Reply(await compose(ctx), summary=SUMMARY)
