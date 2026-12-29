"""Local times of day, and the rules after which an entry wakes its Gem.

A rule is ``{"kind": "once", "at": <time>}`` or ``{"kind": "daily" | "weekdays" |
"weekly" | "monthly", "at": "HH:MM"}``, the last two with their ``days`` (see
:mod:`kohakuterrarium.utils.days`); a weekly one may have one ``day`` instead (0 is Monday).
Or it is ``{"kind": "happening"}`` with a rule of :mod:`kohakuterrarium.utils.timing.happenings`.
"""

import re
from collections.abc import Iterator, Sequence
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

from kohakuterrarium.utils.days import WEEKDAYS, Day, falls_on, read_days
from kohakuterrarium.utils.timing.happenings import in_hours, rule_in, say

WAKE_FORMS = (
    "'in 40m', 'in 2h', 'in 3d', '2026-12-24 09:00', '09:00', 'tomorrow 09:00', "
    "'daily 08:30', 'weekdays 08:30', 'weekly mon thu 08:30', 'monthly 5 last 08:30', "
    "'when charging', 'when tag desk between 18:00-06:00 on mon,thu'"
)
HAPPENING = "happening"
_UNITS = {"m": 60, "h": 3600, "d": 86400}
_IN = re.compile(r"in (\d+(?:\.\d+)?) ?(m|mins?|minutes?|h|hrs?|hours?|d|days?)")
_TIME = r"([01]?\d|2[0-3]):([0-5]\d)"
_DATE = re.compile(rf"(\d{{4}})-(\d\d)-(\d\d)[ t]{_TIME}")
_NEXT = re.compile(rf"(tomorrow )?{_TIME}")
_EVERY = re.compile(rf"(daily|weekdays|weekly|monthly)((?: [a-z]+| \d+)*) {_TIME}")
_FAR = datetime(9000, 1, 1, tzinfo=timezone.utc).timestamp()


def zone_of(name: str) -> tzinfo | None:
    """The time zone of that name; ``None``, which means this computer's, if unknown."""
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (KeyError, OSError, ValueError):
        return None


def offset_of(at: float, zone: tzinfo | None) -> timedelta:
    """How far the clock of ``zone`` is ahead of UTC at ``at``."""
    moment = local(at, zone)
    return (moment if zone else moment.astimezone()).utcoffset() or timedelta()


def zone_to_keep(name: str, now: float) -> str:
    """``name``, or empty where the clock of this computer shows the same all year."""
    zone = zone_of(name)
    if zone is None:
        return ""
    year = (now, now + 91 * 86400, now + 182 * 86400, now + 273 * 86400)
    same = all(offset_of(at, zone) == offset_of(at, None) for at in year)
    return "" if same else name


def local(at: float, zone: tzinfo | None) -> datetime:
    """``at`` as the clock on the wall shows it."""
    return datetime.fromtimestamp(min(max(at, 86400), _FAR), zone)


def on_day(day: date, clock_time: str, zone: tzinfo | None) -> float:
    """The moment when the clock shows ``clock_time`` on ``day``."""
    hour, minute = map(int, clock_time.split(":"))
    moment = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
    return moment.timestamp()


def days_from(at: float, zone: tzinfo | None) -> Iterator[date]:
    """The local day of ``at`` and the days after it, without an end."""
    day = local(at, zone).date()
    while True:
        yield day
        day += timedelta(days=1)


def next_clock_time(clock_time: str, after: float, zone: tzinfo | None) -> float:
    """The next moment later than ``after`` when the clock shows ``clock_time``."""
    return next(
        at
        for day in days_from(after, zone)
        if (at := on_day(day, clock_time, zone)) > after
    )


def in_window(at: float, start: str, end: str, zone: tzinfo | None) -> bool:
    """Whether ``at`` is in the daily window; an empty window holds nothing."""
    shown = local(at, zone).strftime("%H:%M")
    return in_hours(shown, start, end)


def next_by_rule(
    rule: dict[str, Any], after: float, zone: tzinfo | None
) -> float | None:
    """When a rule comes next after ``after``; ``None`` when no time makes it due."""
    kind = rule.get("kind")
    if kind == HAPPENING:
        return None
    if kind == "once":
        at = float(rule["at"])
        return at if at > after else None
    for day in days_from(after, zone):
        fits = (
            kind == "daily"
            or (kind == "weekdays" and day.weekday() < 5)
            or (kind in ("weekly", "monthly") and falls_on(day, _days(rule)))
        )
        at = on_day(day, rule["at"], zone)
        if fits and at > after:
            return at


def _days(rule: dict[str, Any]) -> list[Day]:
    return rule.get("days") or [WEEKDAYS[rule.get("day", 0)]]


def parse_wake(text: str, now: float, zone: tzinfo | None) -> dict[str, Any]:
    """The rule for ``text``; a ``ValueError`` names the forms it can have."""
    if text.strip().lower().startswith("when "):
        try:
            return {"kind": HAPPENING, **rule_in(text)}
        except ValueError as exc:
            raise ValueError(f"{exc}. Use one of {WAKE_FORMS}") from exc
    text = " ".join(text.lower().replace(",", " ").split())
    if found := _IN.fullmatch(text):
        return {"kind": "once", "at": now + float(found[1]) * _UNITS[found[2][0]]}
    if found := _DATE.fullmatch(text):
        day = date(int(found[1]), int(found[2]), int(found[3]))
        try:
            at = on_day(day, f"{found[4]}:{found[5]}", zone)
        except (OSError, OverflowError) as exc:
            raise ValueError(f"{text!r} is outside the calendar") from exc
        return {"kind": "once", "at": at}
    if found := _NEXT.fullmatch(text):
        clock_time = f"{int(found[2]):02}:{found[3]}"
        if found[1]:
            day = local(now, zone).date() + timedelta(days=1)
            return {"kind": "once", "at": on_day(day, clock_time, zone)}
        return {"kind": "once", "at": next_clock_time(clock_time, now, zone)}
    found = _EVERY.fullmatch(text)
    if found and (found[1] in ("weekly", "monthly")) == bool(found[2]):
        rule: dict[str, Any] = {
            "kind": found[1],
            "at": f"{int(found[3]):02}:{found[4]}",
        }
        if found[2]:
            rule["days"] = days = read_days(found[2])
            if any((one in WEEKDAYS) != (found[1] == "weekly") for one in days):
                raise ValueError(f"{text!r} is not a time. Use one of {WAKE_FORMS}")
        return rule
    raise ValueError(f"{text!r} is not a time. Use one of {WAKE_FORMS}")


def said_hours(times: Sequence[str]) -> str:
    """Times of day as a part of a sentence: ``09:00, 13:00 and 21:00``."""
    *before, last = times
    return f"{', '.join(before)} and {last}" if before else last


def say_rule(rule: dict[str, Any], zone: tzinfo | None) -> str:
    """A rule in the words :func:`parse_wake` takes."""
    if rule["kind"] == HAPPENING:
        return say(rule)
    if rule["kind"] == "once":
        return say_time(rule["at"], zone)
    days = _days(rule) if rule["kind"] in ("weekly", "monthly") else []
    return " ".join([rule["kind"], *map(str, days), rule["at"]])


def say_time(at: float, zone: tzinfo | None) -> str:
    return local(at, zone).strftime("%Y-%m-%d %H:%M")


__all__ = [
    "HAPPENING",
    "WAKE_FORMS",
    "days_from",
    "in_window",
    "local",
    "next_by_rule",
    "next_clock_time",
    "on_day",
    "parse_wake",
    "said_hours",
    "say_rule",
    "say_time",
    "zone_of",
]
