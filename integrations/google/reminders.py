"""The calendar event of one reminder: made with a pop-up and an email at its start, deleted by its id (D-078)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from integrations.google.client import CALENDAR_URL, Google, GoogleError, Refused, Unreachable

MINUTES = 15


class MaybeSaved(GoogleError):
    """No clear answer: the event may or may not be on the calendar."""


def _url(calendar_id: str) -> str:
    return f"{CALENDAR_URL}/calendars/{quote(calendar_id, safe='')}/events"


async def add(google: Google, calendar_id: str, event_id: str, title: str, start: datetime) -> None:
    """`event_id` is kept by the caller beforehand, so that it can delete even an event whose reply was lost."""
    zone = start.tzinfo
    assert zone is not None
    end = (start.astimezone(UTC) + timedelta(minutes=MINUTES)).astimezone(zone)
    body = {
        "id": event_id,
        "summary": title,
        "start": {"dateTime": start.isoformat(), "timeZone": str(zone)},
        "end": {"dateTime": end.isoformat(), "timeZone": str(zone)},
        "reminders": {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": 0}, {"method": "email", "minutes": 0}],
        },
    }
    try:
        response = await google.request("POST", _url(calendar_id), json=body)
    except Unreachable as exc:
        raise (MaybeSaved if exc.sent else GoogleError)(str(exc)) from exc
    if response.status_code >= 500:
        raise MaybeSaved(str(Refused(response.status_code)))
    if response.status_code != 200:
        raise Refused(response.status_code)


async def delete(google: Google, calendar_id: str, event_id: str) -> None:
    response = await google.request("DELETE", f"{_url(calendar_id)}/{quote(event_id, safe='')}")
    if response.status_code not in (200, 204, 404, 410):  # gone already is as good
        raise Refused(response.status_code)
