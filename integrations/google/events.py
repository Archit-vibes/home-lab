"""Calendar: list the events of one day, and add one so that a retry cannot add it twice (D-030)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any
from urllib.parse import quote

from core.context import iso_utc
from integrations.google.client import (
    BAD_ANSWER,
    CALENDAR_URL,
    BadAnswer,
    Google,
    GoogleError,
    NotSignedIn,
    Refused,
    SignInFailed,
    Unreachable,
    json_object,
)

PAGE_SIZE = 250
MAX_PAGES = 10
MAX_IDS = 20  # how many ids one title and start may use up: each was taken by an event since changed or deleted
NOT_CONFIRMED = "I couldn't confirm that it was saved. Ask me again: it will not be added twice."


@dataclass(frozen=True)
class Event:
    title: str  # empty when the event has none
    start: datetime | None  # in the given zone; None for an all-day event


@dataclass(frozen=True)
class Day:
    events: list[Event]  # all-day first, then by time
    unreadable: int  # events whose time could not be read


def _events_url(calendar_id: str) -> str:
    return f"{CALENDAR_URL}/calendars/{quote(calendar_id, safe='')}/events"


def _moment(value: Any, zone: tzinfo) -> datetime | None:
    """A `dateTime` in `zone`, or None when it is not one with an offset."""
    if not isinstance(value, str):
        return None
    try:
        found = datetime.fromisoformat(value)
        return found.astimezone(zone) if found.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _on_day(item: Any, day: date, zone: tzinfo) -> Event | None:
    """The event if it starts on `day` or, being all-day, covers it. Raises ValueError when unreadable."""
    if not isinstance(item, dict) or not isinstance(start := item.get("start"), dict):
        raise ValueError("no start")
    summary = item.get("summary")
    title = summary if isinstance(summary, str) else ""
    if "date" in start:
        first = _date(start["date"])
        if first is None:
            raise ValueError("bad date")
        end = item.get("end")
        after = _date(end.get("date")) if isinstance(end, dict) else None  # the end date is exclusive
        return Event(title, None) if first <= day < (after or first + timedelta(days=1)) else None
    moment = _moment(start.get("dateTime"), zone)
    if moment is None:
        raise ValueError("bad time")
    return Event(title, moment) if moment.date() == day else None  # not one running over from before (AC-03)


async def events_on(google: Google, calendar_id: str, day: date, zone: tzinfo) -> Day:
    params: dict[str, str] = {
        "singleEvents": "true",
        "orderBy": "startTime",
        "timeMin": datetime.combine(day, time(), zone).isoformat(),
        "timeMax": datetime.combine(day + timedelta(days=1), time(), zone).isoformat(),
        "maxResults": str(PAGE_SIZE),
    }
    events: list[Event] = []
    unreadable = 0
    for _ in range(MAX_PAGES):
        body = await google.get_json(_events_url(calendar_id), params=params)
        items = body.get("items")
        if not isinstance(items, list):
            raise BadAnswer(BAD_ANSWER)
        for item in items:
            try:
                if event := _on_day(item, day, zone):
                    events.append(event)
            except ValueError:
                unreadable += 1
        token = body.get("nextPageToken")
        if not isinstance(token, str) or not token:
            break
        params["pageToken"] = token
    else:
        raise BadAnswer("That day has too many events to read.")
    events.sort(key=lambda event: (event.start is not None, event.start.timestamp() if event.start else 0))
    return Day(events, unreadable)


def event_id(title: str, start: datetime, n: int = 0) -> str:
    """Hex SHA-256, which is within Google's base32hex alphabet (a-v and 0-9)."""
    text = f"{title}|{iso_utc(start)}" + (f"|{n}" if n else "")
    return hashlib.sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()


async def add_event(google: Google, calendar_id: str, title: str, start: datetime, minutes: int) -> None:
    """Return once the event is known to be on the calendar; otherwise raise with what happened."""
    zone = start.tzinfo
    assert zone is not None  # a naive start would be stored in the calendar's zone, not ours
    end = (start.astimezone(UTC) + timedelta(minutes=minutes)).astimezone(zone)
    when = {
        "start": {"dateTime": start.isoformat(), "timeZone": str(zone)},
        "end": {"dateTime": end.isoformat(), "timeZone": str(zone)},
    }
    for n in range(MAX_IDS):
        identifier = event_id(title, start, n)
        try:
            response = await google.request(
                "POST", _events_url(calendar_id), json={"id": identifier, "summary": title, **when}
            )
        except Unreachable as exc:
            if exc.sent:
                raise GoogleError(NOT_CONFIRMED) from exc
            raise GoogleError(f"{exc} Nothing was saved.") from exc
        except BadAnswer as exc:
            raise GoogleError(NOT_CONFIRMED) from exc
        if response.status_code == 409:
            if await _is_saved(google, calendar_id, identifier, title, start):
                return
            continue
        if response.status_code >= 500:
            raise GoogleError(NOT_CONFIRMED)
        if response.status_code != 200:
            raise Refused(response.status_code)
        try:
            saved = json_object(response)
        except BadAnswer as exc:
            raise GoogleError(NOT_CONFIRMED) from exc
        if saved.get("id") != identifier:
            raise GoogleError(NOT_CONFIRMED)
        return
    raise GoogleError("I couldn't add it. Nothing was saved.")


async def _is_saved(google: Google, calendar_id: str, identifier: str, title: str, start: datetime) -> bool:
    """Whether the event holding this id is the one asked for: not cancelled, same title and start (BL-04)."""
    try:
        response = await google.request("GET", f"{_events_url(calendar_id)}/{identifier}")
        if response.status_code in (404, 410):
            return False
        if response.status_code != 200:
            raise GoogleError(NOT_CONFIRMED)
        found = json_object(response)
    except (NotSignedIn, SignInFailed):
        raise
    except GoogleError as exc:
        raise GoogleError(NOT_CONFIRMED) from exc
    begins = found.get("start")
    moment = _moment(begins.get("dateTime"), start.tzinfo) if isinstance(begins, dict) and start.tzinfo else None
    return found.get("status") != "cancelled" and found.get("summary") == title and moment == start
