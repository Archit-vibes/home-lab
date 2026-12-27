"""Calendar: read today's or tomorrow's events, and add one after a yes. Nothing is changed or deleted."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any

from core.context import Context
from core.skills.api import Confirmation, Reply, SkillError
from integrations.google import one_line
from integrations.google.client import Google, GoogleError
from integrations.google.events import Event, add_event, events_on

DEFAULT_CALENDAR = "primary"
DEFAULT_MINUTES = 60
MAX_MINUTES = 24 * 60
MAX_LISTED = 20
ADD_SUMMARY = "Calendar event."


def check_config(config: Mapping[str, Any]) -> str | None:
    calendar = config.get("calendar_id", DEFAULT_CALENDAR)
    if not isinstance(calendar, str) or not calendar.strip():
        return "calendar_id must be a calendar's id, such as primary."
    minutes = config.get("event_minutes", DEFAULT_MINUTES)
    if type(minutes) is not int or not 0 < minutes <= MAX_MINUTES:
        return f"event_minutes must be a whole number from 1 to {MAX_MINUTES}."
    return None


def _google(ctx: Context) -> Google:
    return Google(ctx.http, ctx.settings, ctx.clock)


def _clock_time(moment: time | datetime) -> str:
    """`5 PM`, `9:30 AM`."""
    minutes = f":{moment.minute:02}" if moment.minute else ""
    return f"{moment.hour % 12 or 12}{minutes} {'AM' if moment.hour < 12 else 'PM'}"


def _long_date(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B %Y}"


def _skipped(day: date, at: time, zone: tzinfo) -> bool:
    """Whether the clocks jump over this local time, so no event can start then (BL-48).

    A time that occurs twice, when the clocks go back, is not skipped: the first of the two is used.
    """
    local = datetime.combine(day, at)
    return local.replace(tzinfo=zone).astimezone(UTC).astimezone(zone).replace(tzinfo=None) != local


def _line(event: Event) -> str:
    when = _clock_time(event.start) if event.start else "All day"
    return f"{when}: {one_line(event.title) or '(no title)'}"


async def _read(ctx: Context, day: date, word: str) -> Reply:
    calendar = ctx.config.get("calendar_id", DEFAULT_CALENDAR)
    summary = f"Read {word}'s calendar."
    try:
        found = await events_on(_google(ctx), calendar, day, ctx.clock.zone)
    except GoogleError as exc:
        ctx.log.warning("google_failed", skill="calendar", error_type=type(exc).__name__)
        raise SkillError(str(exc), summary=summary) from exc
    total = len(found.events)
    if total:
        lines = [f"You have {total} {'event' if total == 1 else 'events'} {word}."]
        lines += [_line(event) for event in found.events[:MAX_LISTED]]
        if total > MAX_LISTED:
            lines.append(f"And {total - MAX_LISTED} more.")
    else:
        lines = [] if found.unreadable else [f"You have nothing on your calendar {word}."]
    if found.unreadable:
        lines.append(f"I couldn't read {found.unreadable} of the events.")
    return Reply("\n".join(lines), summary=summary)


async def today(ctx: Context) -> Reply:
    return await _read(ctx, ctx.clock.now().date(), "today")


async def tomorrow(ctx: Context) -> Reply:
    return await _read(ctx, ctx.clock.now().date() + timedelta(days=1), "tomorrow")


async def confirm_add(ctx: Context, event: str, day: date, time: time) -> Confirmation:
    try:
        _google(ctx).signed_in()  # better said now than after the yes
    except GoogleError as exc:
        raise SkillError(str(exc), summary=ADD_SUMMARY) from exc
    if _skipped(day, time, ctx.clock.zone):
        raise SkillError(
            f"There is no {_clock_time(time)} on {_long_date(day)}: the clocks skip it. "
            "Nothing was saved. Say another time.",
            summary=ADD_SUMMARY,
        )
    calendar = ctx.config.get("calendar_id", DEFAULT_CALENDAR)
    where = "your main calendar" if calendar == DEFAULT_CALENDAR else "the calendar set in the settings"
    minutes = ctx.config.get("event_minutes", DEFAULT_MINUTES)
    question = f"Add “{event}” on {_long_date(day)} at {_clock_time(time)}, for {minutes} minutes, to {where}?"
    return Confirmation(question, {"event": event, "day": day, "time": time})


async def add(ctx: Context, event: str, day: date, time: time) -> Reply:
    start = datetime.combine(day, time, ctx.clock.zone)
    calendar = ctx.config.get("calendar_id", DEFAULT_CALENDAR)
    try:
        await add_event(_google(ctx), calendar, event, start, ctx.config.get("event_minutes", DEFAULT_MINUTES))
    except GoogleError as exc:
        ctx.log.warning("google_failed", skill="calendar", error_type=type(exc).__name__)
        raise SkillError(str(exc), summary=ADD_SUMMARY) from exc
    return Reply(f"Added “{event}” on {_long_date(day)} at {_clock_time(time)}.", summary=ADD_SUMMARY)
