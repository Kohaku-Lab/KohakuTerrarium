"""The days a schedule names: weekdays and days of the month."""

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LAST = "last"
DAYS_FORM = "weekdays (mon to sun), days of the month (1 to 31) or last"
_NAMES = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

Day = int | str


def read_days(given: Any) -> list[Day]:
    """The days in ``given``, a list, one day or a text of several; each once, in order.

    Weekdays come out as in ``WEEKDAYS``, days of the month as numbers. A ``ValueError``
    says what is no day.
    """
    if isinstance(given, str):
        given = given.replace(",", " ").split()
    elif not isinstance(given, (list, tuple)):
        given = [given]
    if not given:
        raise ValueError(f"no day is named; name {DAYS_FORM}")
    return sorted({_day(one) for one in given}, key=_order)


def falls_on(day: date, days: Iterable[Day]) -> bool:
    """Whether ``day`` is one of ``days``; one its month does not have is its last day."""
    if WEEKDAYS[day.weekday()] in days or day.day in days:
        return True
    if (day + timedelta(days=1)).month == day.month:
        return False
    return any(one == LAST or (isinstance(one, int) and one > day.day) for one in days)


def _day(one: Any) -> Day:
    word = str(one).strip().lower()
    if word == LAST:
        return LAST
    if word.isdecimal() and 1 <= int(word) <= 31:
        return int(word)
    if len(word) >= 3:
        for name in _NAMES:
            if name.startswith(word):
                return name[:3]
    raise ValueError(f"{one!r} is no day; name {DAYS_FORM}")


def _order(day: Day) -> int:
    if isinstance(day, int):
        return len(WEEKDAYS) + day
    return 99 if day == LAST else WEEKDAYS.index(day)


__all__ = ["DAYS_FORM", "Day", "LAST", "WEEKDAYS", "falls_on", "read_days"]
