"""Reminders: kept in Jarvis's database, added to Google Calendar when possible, told on open pages when due."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from core.context import Context, iso_utc
from core.skills.api import Confirmation, Notice, Reply, SkillError
from integrations.google import reminders as calendar
from integrations.google.accounts import ENV_SLOT, NONE_YET, Account, load
from integrations.google.client import Google, GoogleError

DEFAULT_CALENDAR = "primary"
KEPT = timedelta(hours=24)  # after it was due, for a page that missed it
LATE = timedelta(seconds=60)  # told this much after its time: the time is said too
MAX_MINUTES = 7 * 24 * 60
MAX_LISTED = 20
SUMMARY = "Reminder."
PAGE_ONLY = "It is not in your calendar, so you will only hear it on an open Jarvis page."
UNSURE = "I couldn't confirm it reached your calendar, so count on hearing it only on an open Jarvis page."
EVENT_LEFT = "I couldn't remove its calendar event, so delete that in your calendar."
_UNITS = (  # to nineteen
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}


@dataclass(frozen=True)
class Item:
    id: int
    text: str
    due: datetime  # in the configured zone


def check_config(config: Mapping[str, Any]) -> str | None:
    found = config.get("calendar_id", DEFAULT_CALENDAR)
    if not isinstance(found, str) or not found.strip():
        return "calendar_id must be a calendar's id, such as primary."
    return None


def _number(said: str) -> int | None:
    words = said.casefold().replace("-", " ").split()
    match words:
        case [digits] if digits.isascii() and digits.isdigit() and len(digits) < 7:
            return int(digits)
        case ["a" | "an"]:
            return 1
        case [unit] if unit in _UNITS:
            return _UNITS.index(unit) + 1
        case [ten] if ten in _TENS:
            return _TENS[ten]
        case [ten, unit] if ten in _TENS and unit in _UNITS[:9]:
            return _TENS[ten] + _UNITS.index(unit) + 1
    return None


def _when(due: datetime, today: date) -> str:
    """`today at 5 PM`, `tomorrow at 9:30 AM`, `on Friday 8 January at noon`."""
    minutes = f":{due.minute:02}" if due.minute else ""
    clock = f"{due.hour % 12 or 12}{minutes} {'AM' if due.hour < 12 else 'PM'}"
    days = (due.date() - today).days
    day = {-1: "yesterday", 0: "today", 1: "tomorrow"}.get(days, f"on {due:%A} {due.day} {due:%B}")
    return f"{day} at {clock}"


async def _account(ctx: Context, slot: str) -> Account | None:
    return next((one for one in await load(ctx.db, ctx.settings) if one.slot == slot), None)


async def _ask(ctx: Context, text: str, due: datetime) -> Confirmation:
    found = await load(ctx.db, ctx.settings)
    slot = found[0].slot if found else None
    named = f" It goes to your {found[0].name} calendar." if len(found) > 1 else ""
    today = ctx.clock.now().date()
    when = _when(due, today)
    if (due.date() - today).days in (0, 1):
        when = when.replace(" at ", f", {due:%A} {due.day} {due:%B}, at ", 1)
    return Confirmation(f"Remind you to “{text}” {when}?{named}", {"text": text, "due": due, "slot": slot})


async def confirm_add_at(ctx: Context, text: str, time: time) -> Confirmation:
    now = ctx.clock.now()
    due = datetime.combine(now.date(), time, ctx.clock.zone)
    if due <= now:  # the question then says "tomorrow"
        due = datetime.combine(now.date() + timedelta(days=1), time, ctx.clock.zone)
    return await _ask(ctx, text, due)


async def confirm_add_on(ctx: Context, text: str, day: date, time: time) -> Confirmation:
    return await _ask(ctx, text, datetime.combine(day, time, ctx.clock.zone))


async def _ahead(ctx: Context, text: str, said: str, unit: int) -> Confirmation:
    number = _number(said)
    if number is None or not 0 < number * unit <= MAX_MINUTES:
        raise SkillError("Say a number of minutes or hours, up to a week ahead.", summary=SUMMARY)
    now = ctx.clock.utcnow().replace(microsecond=0)
    return await _ask(ctx, text, (now + timedelta(minutes=number * unit)).astimezone(ctx.clock.zone))


async def confirm_add_in_minutes(ctx: Context, text: str, number: str) -> Confirmation:
    return await _ahead(ctx, text, number, 1)


async def confirm_add_in_hours(ctx: Context, text: str, number: str) -> Confirmation:
    return await _ahead(ctx, text, number, 60)


def _google(ctx: Context, account: Account | None) -> Google:
    if account is None:
        raise GoogleError(NONE_YET)
    return Google(ctx.http, ctx.settings, ctx.clock, account)


async def _add(ctx: Context, text: str, due: datetime, slot: str | None) -> Reply:
    now = ctx.clock.utcnow()
    await ctx.db.execute("DELETE FROM reminders WHERE due_at < ?", (iso_utc(now - KEPT),))
    account = await _account(ctx, slot) if slot else None
    # The calendar set in the settings belongs to the `.env` account, as in the calendar skill.
    calendar_id = ctx.config.get("calendar_id", DEFAULT_CALENDAR) if slot == ENV_SLOT else DEFAULT_CALENDAR
    event_id = uuid.uuid4().hex
    # Saved first: whatever Google does, the reminder is kept.
    row = await ctx.db.execute(
        "INSERT INTO reminders (text, due_at, account, calendar_id, event_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (text, iso_utc(due), slot, calendar_id, event_id, iso_utc(now)),
    )
    done = f"I'll remind you to “{text}” {_when(due, ctx.clock.now().date())}."
    try:
        await calendar.add(_google(ctx, account), calendar_id, event_id, text, due)
    except calendar.MaybeSaved as exc:
        ctx.log.warning("google_failed", skill="reminders", error_type=type(exc).__name__)
        return Reply(f"{done} {UNSURE}", summary=SUMMARY)
    except GoogleError as exc:
        ctx.log.warning("google_failed", skill="reminders", error_type=type(exc).__name__)
        await ctx.db.execute("UPDATE reminders SET event_id = NULL WHERE id = ?", (row,))
        return Reply(f"{done} {PAGE_ONLY}", summary=SUMMARY)
    return Reply(f"{done} It is in your calendar too.", summary=SUMMARY)


async def add_at(ctx: Context, text: str, due: datetime, slot: str | None) -> Reply:
    return await _add(ctx, text, due, slot)


async def add_on(ctx: Context, text: str, due: datetime, slot: str | None) -> Reply:
    return await _add(ctx, text, due, slot)


async def add_in_minutes(ctx: Context, text: str, due: datetime, slot: str | None) -> Reply:
    return await _add(ctx, text, due, slot)


async def add_in_hours(ctx: Context, text: str, due: datetime, slot: str | None) -> Reply:
    return await _add(ctx, text, due, slot)


def _item(ctx: Context, row: Any) -> Item:
    return Item(row["id"], row["text"], datetime.fromisoformat(row["due_at"]).astimezone(ctx.clock.zone))


async def upcoming(ctx: Context) -> list[Item]:
    """Those not yet due, soonest first."""
    rows = await ctx.db.fetch_all(
        "SELECT id, text, due_at FROM reminders WHERE due_at > ? ORDER BY due_at, id", (iso_utc(ctx.clock.utcnow()),)
    )
    return [_item(ctx, row) for row in rows]


async def coming(ctx: Context) -> Reply:
    found = await upcoming(ctx)
    if not found:
        return Reply("You have no reminders coming.", summary=SUMMARY)
    today = ctx.clock.now().date()
    lines = [f"You have {len(found)} {'reminder' if len(found) == 1 else 'reminders'}."]
    lines += [f"{_capital(_when(item.due, today))}: {item.text}" for item in found[:MAX_LISTED]]
    if len(found) > MAX_LISTED:
        lines.append(f"And {len(found) - MAX_LISTED} more.")
    return Reply("\n".join(lines), summary=SUMMARY)


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


async def cancel(ctx: Context, id: int) -> str | None:
    """Remove one coming reminder, and the calendar event it made. None if there is no such one, else what to say."""
    async with ctx.db.transaction() as tx:
        row = await tx.fetch_one(
            "SELECT * FROM reminders WHERE id = ? AND due_at > ?", (id, iso_utc(ctx.clock.utcnow()))
        )
        if not row:
            return None
        await tx.execute("DELETE FROM reminders WHERE id = ?", (id,))
    done = f"Cancelled the reminder “{row['text']}”."
    if row["event_id"]:
        try:
            account = await _account(ctx, row["account"])
            await calendar.delete(_google(ctx, account), row["calendar_id"], row["event_id"])
        except GoogleError as exc:
            ctx.log.warning("google_failed", skill="reminders", error_type=type(exc).__name__)
            return f"{done} {EVENT_LEFT}"
    return done


async def confirm_cancel_last(ctx: Context) -> Confirmation:
    row = await ctx.db.fetch_one(
        "SELECT id, text, due_at FROM reminders WHERE due_at > ? ORDER BY id DESC LIMIT 1",
        (iso_utc(ctx.clock.utcnow()),),
    )
    if not row:
        raise SkillError("You have no reminders coming.", summary=SUMMARY)
    item = _item(ctx, row)
    question = f"Cancel the reminder to “{item.text}” {_when(item.due, ctx.clock.now().date())}?"
    return Confirmation(question, {"id": item.id})


async def cancel_last(ctx: Context, id: int) -> Reply:
    said = await cancel(ctx, id)
    return Reply(said or "That reminder is no longer coming.", summary=SUMMARY)


async def notices(ctx: Context) -> list[Notice]:
    now = ctx.clock.utcnow()
    rows = await ctx.db.fetch_all(
        "SELECT id, text, due_at, told_at FROM reminders WHERE due_at <= ? AND due_at >= ?",
        (iso_utc(now), iso_utc(now - KEPT)),
    )
    found = []
    for row in rows:
        item = _item(ctx, row)
        late = now - item.due > LATE
        said = f"Reminder from {_when(item.due, ctx.clock.now().date())}" if late else "Reminder"
        found.append(Notice(item.id, item.due, f"{said}: {item.text}", row["told_at"] is not None))
    return found


async def noticed(ctx: Context, id: int) -> None:
    await ctx.db.execute("UPDATE reminders SET told_at = ? WHERE id = ?", (iso_utc(ctx.clock.utcnow()), id))
