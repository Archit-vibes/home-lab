"""Day and time parsing at the edges: month, year and leap ends, midnight, junk (contracts section 6, D-015)."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from core.matcher.daytime import DayTimeError, parse_day, parse_time

ZONE = ZoneInfo("Asia/Kolkata")


def at_noon(day: date) -> datetime:
    return datetime.combine(day, time(12), ZONE)


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2027, 1, 31), date(2027, 2, 1)),
        (date(2027, 4, 30), date(2027, 5, 1)),
        (date(2027, 2, 28), date(2027, 3, 1)),
        (date(2028, 2, 28), date(2028, 2, 29)),
        (date(2028, 2, 29), date(2028, 3, 1)),
        (date(2100, 2, 28), date(2100, 3, 1)),  # a century that is no leap year
        (date(2027, 12, 31), date(2028, 1, 1)),
    ],
)
def test_tomorrow_crosses_month_and_year_ends(today: date, expected: date) -> None:
    assert parse_day("tomorrow", today, None, at_noon(today)) == expected


def test_a_weekday_crosses_the_year_end() -> None:
    today = date(2027, 12, 31)  # a Friday
    assert parse_day("monday", today, None, at_noon(today)) == date(2028, 1, 3)
    assert parse_day("thursday", today, None, at_noon(today)) == date(2028, 1, 6)


@pytest.mark.parametrize(
    ("at", "expected"),
    [
        (None, date(2027, 1, 1)),
        (time(12, 1), date(2027, 1, 1)),
        (time(12, 0), date(2027, 1, 8)),  # that very minute is no longer ahead
        (time(0, 0), date(2027, 1, 8)),  # midnight at the start of today is over
    ],
)
def test_todays_weekday_needs_the_time_to_be_ahead(at: time | None, expected: date) -> None:
    today = date(2027, 1, 1)
    assert parse_day("friday", today, at, at_noon(today)) == expected


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2028, 3, 1), date(2032, 2, 29)),
        (date(2097, 1, 1), date(2104, 2, 29)),  # 2100 has none: the longest wait there is
    ],
)
def test_the_next_29_february(today: date, expected: date) -> None:
    assert parse_day("February 29", today, None, at_noon(today)) == expected


def test_the_last_day_of_a_month_comes_round_next_year() -> None:
    today = date(2027, 1, 31)
    assert parse_day("31 January", today, time(9), at_noon(today)) == date(2028, 1, 31)
    assert parse_day("31 December", date(2027, 12, 31), None, at_noon(date(2027, 12, 31))) == date(2027, 12, 31)
    assert parse_day("1 January", date(2027, 12, 31), None, at_noon(date(2027, 12, 31))) == date(2028, 1, 1)


@pytest.mark.parametrize(
    "text",
    ["31 June", "32 January", "100 March", "-1 March", "March", "5", "march march", "5 March 2027", "today tomorrow"],
)
def test_impossible_or_half_said_days(text: str) -> None:
    with pytest.raises(DayTimeError):
        parse_day(text, date(2027, 1, 1), None, at_noon(date(2027, 1, 1)))


def test_overlong_input_is_refused_at_once() -> None:
    with pytest.raises(DayTimeError, match="day"):
        parse_day("5 March" + " " * 40, date(2027, 1, 1), None, at_noon(date(2027, 1, 1)))
    with pytest.raises(DayTimeError, match="time"):
        parse_time("5 pm" + "!" * 40)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12:00 am", time(0)),
        ("12:59 am", time(0, 59)),
        ("12:00 pm", time(12)),
        ("00:00", time(0)),
        ("23:59", time(23, 59)),
        ("13:00", time(13)),
        ("Midnight.", time(0)),
        ("twelve am", time(0)),
        ("twelve fifty nine pm", time(12, 59)),
        ("five-thirty PM", time(17, 30)),
        ("5 p. m.", time(17)),
    ],
)
def test_times_around_noon_and_midnight(text: str, expected: time) -> None:
    assert parse_time(text) == expected


@pytest.mark.parametrize("text", ["12:00", "1:00", "12:59", "12"])
def test_a_time_that_could_be_either_half_asks(text: str) -> None:
    with pytest.raises(DayTimeError, match="am or pm"):
        parse_time(text)


@pytest.mark.parametrize(
    "text",
    ["noon pm", "midnight am", "12 noon", "5:3 pm", "5:030 pm", "five sixty pm", "half past five pm", "-5 pm", "am"],
)
def test_malformed_times_are_refused(text: str) -> None:
    with pytest.raises(DayTimeError):
        parse_time(text)
