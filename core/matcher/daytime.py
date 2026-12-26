"""The fixed list of day and time forms (contracts section 6, D-015)."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
RELATIVE_DAYS = ("today", "tomorrow")
_UNITS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
_HOURS = {word: number for number, word in enumerate((*_UNITS, "ten", "eleven", "twelve"), 1)}
_TEENS = ("ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}

# No accepted form is longer. A wrong split of a long sentence is turned away at once.
_LONGEST = 40
UNKNOWN_DAY = "I don't understand that day."
UNKNOWN_TIME = "I don't understand that time."


class DayTimeError(ValueError):
    """The message says what is wrong, in words to show and speak."""


def parse_day(text: str, today: date, at: time | None, now: datetime) -> date:
    """`at` is the time asked for, if any: a weekday means today only when that time is still ahead."""
    if len(text) > _LONGEST:
        raise DayTimeError(UNKNOWN_DAY)
    parts = text.casefold().replace(",", " ").strip(" .?!").split()
    if parts == ["today"]:
        return today
    if parts == ["tomorrow"]:
        return today + timedelta(days=1)
    if len(parts) == 1 and parts[0] in WEEKDAYS:
        ahead = (WEEKDAYS.index(parts[0]) - today.weekday()) % 7
        if ahead == 0 and at is not None and at <= now.time():
            ahead = 7
        return today + timedelta(days=ahead)
    if len(parts) == 2:
        number, month = parts if parts[1] in MONTHS else parts[::-1]
        if month in MONTHS and re.fullmatch(r"\d{1,2}", number):
            return _next_date(int(number), MONTHS.index(month) + 1, today, at, now)
    raise DayTimeError(UNKNOWN_DAY)


def _next_date(day: int, month: int, today: date, at: time | None, now: datetime) -> date:
    """The next time that date comes round: today only while `at` is ahead. 29 February waits for a leap year."""
    for year in range(today.year, today.year + 9):
        try:
            found = date(year, month, day)
        except ValueError:
            continue
        if found > today or (found == today and (at is None or at > now.time())):
            return found
    raise DayTimeError("There is no such date.")


def parse_time(text: str) -> time:
    if len(text) > _LONGEST:
        raise DayTimeError(UNKNOWN_TIME)
    cleaned = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text.casefold()).strip(" .,?!")
    if cleaned == "noon":
        return time(12)
    if cleaned == "midnight":
        return time(0)
    half = None
    if match := re.fullmatch(r"(.*?)\s*(am|pm)", cleaned):
        cleaned, half = match[1], match[2]
    elif match := re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", cleaned):
        hour = int(match[1])
        if match[1].startswith("0") or hour == 0 or hour > 12:
            return time(hour, int(match[2]))
    hour, minute = _clock_reading(cleaned)
    if half is None:
        raise DayTimeError("Do you mean am or pm? Please say it again with one.")
    return time(hour % 12 + (12 if half == "pm" else 0), minute)


def _clock_reading(text: str) -> tuple[int, int]:
    """An hour from 1 to 12 and the minutes, written in digits or in words."""
    if match := re.fullmatch(r"(\d{1,2})(?::([0-5]\d))?", text):
        hour, minute = int(match[1]), int(match[2] or 0)
    else:
        first, *rest = text.replace("-", " ").split() or [""]
        hour, minute = _HOURS.get(first, 0), _minutes(rest)
    if not 1 <= hour <= 12:
        raise DayTimeError(UNKNOWN_TIME)
    return hour, minute


def _minutes(parts: list[str]) -> int:
    match parts:
        case []:
            return 0
        case ["oh", unit] if unit in _UNITS:
            return _UNITS.index(unit) + 1
        case [teen] if teen in _TEENS:
            return _TEENS.index(teen) + 10
        case [ten] if ten in _TENS:
            return _TENS[ten]
        case [ten, unit] if ten in _TENS and unit in _UNITS:
            return _TENS[ten] + _UNITS.index(unit) + 1
    raise DayTimeError(UNKNOWN_TIME)
