"""Calendar: read today's or tomorrow's events, and add one after a yes. Nothing is changed or deleted."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any

from core.context import Context
from core.skills.api import Confirmation, Reply, SkillError
from integrations.google import one_line
from integrations.google.accounts import ENV_SLOT, NONE_YET, Account, find, load, unknown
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


async def _accounts(ctx: Context, summary: str) -> list[Account]:
    found = await load(ctx.db, ctx.settings)
    if not found:
        raise SkillError(NONE_YET, summary=summary)
    return found


async def _meant(ctx: Context, said: str, summary: str) -> tuple[Account, list[Account]]:
    """The account named (the default when none was), and all of them."""
    found = await _accounts(ctx, summary)
    meant = find(found, said) if said else found[0]
    if meant is None:
        raise SkillError(f"{unknown(found, said)} Nothing was done.", summary=summary)
    return meant, found


def _google(ctx: Context, account: Account) -> Google:
    return Google(ctx.http, ctx.settings, ctx.clock, account)


def _calendar(ctx: Context, account: Account) -> str:
    """The calendar set in the settings belongs to the `.env` account; the others use their main one."""
    return ctx.config.get("calendar_id", DEFAULT_CALENDAR) if account.slot == ENV_SLOT else DEFAULT_CALENDAR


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


async def _read(ctx: Context, day: date, word: str, said: str = "") -> Reply:
    summary = f"Read {word}'s calendar."
    account, known = await _meant(ctx, said, summary)
    named = len(known) > 1
    try:
        found = await events_on(_google(ctx, account), _calendar(ctx, account), day, ctx.clock.zone)
    except GoogleError as exc:
        ctx.log.warning("google_failed", skill="calendar", error_type=type(exc).__name__)
        raise SkillError(f"For {account.name}: {exc}" if named else str(exc), summary=summary) from exc
    total = len(found.events)
    whose = f"your {account.name} calendar" if named else "your calendar"
    if total:
        on = f" on {whose}" if named else ""
        lines = [f"You have {total} {'event' if total == 1 else 'events'} {word}{on}."]
        lines += [_line(event) for event in found.events[:MAX_LISTED]]
        if total > MAX_LISTED:
            lines.append(f"And {total - MAX_LISTED} more.")
    else:
        lines = [] if found.unreadable else [f"You have nothing on {whose} {word}."]
    if found.unreadable:
        lines.append(f"I couldn't read {found.unreadable} of the events.")
    return Reply("\n".join(lines), summary=summary)


async def today(ctx: Context) -> Reply:
    return await _read(ctx, ctx.clock.now().date(), "today")


async def tomorrow(ctx: Context) -> Reply:
    return await _read(ctx, ctx.clock.now().date() + timedelta(days=1), "tomorrow")


async def today_on(ctx: Context, account: str) -> Reply:
    return await _read(ctx, ctx.clock.now().date(), "today", account)


async def tomorrow_on(ctx: Context, account: str) -> Reply:
    return await _read(ctx, ctx.clock.now().date() + timedelta(days=1), "tomorrow", account)


def _question(ctx: Context, event: str, day: date, time: time, account: Account, known: list[Account]) -> str:
    """The yes or no question. It names the account whenever there is more than one."""
    try:
        _google(ctx, account).signed_in()  # better said now than after the yes
    except GoogleError as exc:
        raise SkillError(f"For {account.name}: {exc}" if len(known) > 1 else str(exc), summary=ADD_SUMMARY) from exc
    if _skipped(day, time, ctx.clock.zone):
        raise SkillError(
            f"There is no {_clock_time(time)} on {_long_date(day)}: the clocks skip it. "
            "Nothing was saved. Say another time.",
            summary=ADD_SUMMARY,
        )
    main = _calendar(ctx, account) == DEFAULT_CALENDAR
    where = "your main calendar" if main else "the calendar set in the settings"
    if len(known) > 1:
        where += f" on the “{account.name}” account"
    minutes = ctx.config.get("event_minutes", DEFAULT_MINUTES)
    return f"Add “{event}” on {_long_date(day)} at {_clock_time(time)}, for {minutes} minutes, to {where}?"


async def confirm_add(ctx: Context, event: str, day: date, time: time) -> Confirmation:
    account, known = await _meant(ctx, "", ADD_SUMMARY)
    question = _question(ctx, event, day, time, account, known)
    return Confirmation(question, {"event": event, "day": day, "time": time})


async def confirm_add_on(ctx: Context, event: str, day: date, time: time, account: str) -> Confirmation:
    meant, known = await _meant(ctx, account, ADD_SUMMARY)
    question = _question(ctx, event, day, time, meant, known)
    return Confirmation(question, {"event": event, "day": day, "time": time, "account": meant.name})


async def confirm_add_to(ctx: Context, event: str, account: str, day: date, time: time) -> Confirmation:
    found = await _accounts(ctx, ADD_SUMMARY)
    meant = find(found, account)
    if meant is None:  # not an account: "talk to mum" is the title
        event, meant = f"{event} to {account}", found[0]
    question = _question(ctx, event, day, time, meant, found)
    return Confirmation(question, {"event": event, "account": meant.name, "day": day, "time": time})


async def _add(ctx: Context, event: str, day: date, time: time, name: str) -> Reply:
    found = await _accounts(ctx, ADD_SUMMARY)
    # Exactly the account the question named, never a near one.
    account = found[0] if not name else next((one for one in found if one.name == name), None)
    if account is None:
        raise SkillError(f"The account {name} is not set up any more. Nothing was saved.", summary=ADD_SUMMARY)
    start = datetime.combine(day, time, ctx.clock.zone)
    minutes = ctx.config.get("event_minutes", DEFAULT_MINUTES)
    try:
        await add_event(_google(ctx, account), _calendar(ctx, account), event, start, minutes)
    except GoogleError as exc:
        ctx.log.warning("google_failed", skill="calendar", error_type=type(exc).__name__)
        raise SkillError(f"For {account.name}: {exc}" if len(found) > 1 else str(exc), summary=ADD_SUMMARY) from exc
    on = f" to {account.name}" if len(found) > 1 else ""
    return Reply(f"Added “{event}” on {_long_date(day)} at {_clock_time(time)}{on}.", summary=ADD_SUMMARY)


async def add(ctx: Context, event: str, day: date, time: time) -> Reply:
    return await _add(ctx, event, day, time, "")


async def add_on(ctx: Context, event: str, day: date, time: time, account: str) -> Reply:
    return await _add(ctx, event, day, time, account)


async def add_to(ctx: Context, event: str, account: str, day: date, time: time) -> Reply:
    return await _add(ctx, event, day, time, account)


async def hint_words(ctx: Context) -> list[str]:
    found = await load(ctx.db, ctx.settings)
    return [word for one in found for word in (one.name, *one.also)] if len(found) > 1 else []
