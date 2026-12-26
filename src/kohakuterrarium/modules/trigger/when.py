"""When a schedule or a happening fires, as a config, a creature or a user writes it."""

import re
from typing import Any

from kohakuterrarium.core.config.check.creature import TRIGGERS_WITH_NEEDS
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger.happening import read_happening
from kohakuterrarium.utils.days import read_days
from kohakuterrarium.utils.timing.happenings import rule_in, say
from kohakuterrarium.utils.wording.config_values import wrong_kind

# How a schedule says its time, with the lowest and the highest number.
_TIMES = {"daily_at": None, "hourly_at": (0, 59), "every_minutes": (1, 24 * 60)}
_CLOCK = re.compile(r"([01]?\d|2[0-3]):[0-5]\d")
_EXAMPLE = TRIGGERS_WITH_NEEDS["schedule"][1]


def read_when(options: dict[str, Any]) -> dict[str, Any]:
    """The one time of a schedule and its ``days``, if it names some; else a ConfigError."""
    given = {key: options[key] for key in _TIMES if options.get(key) is not None}
    if len(given) != 1:
        found = ", ".join(given) or "none"
        raise ConfigError(
            f"A schedule needs one of {', '.join(_TIMES)}, but it has {found}; "
            f"write for example `{_EXAMPLE}`"
        )
    key, value = next(iter(given.items()))
    if key == "daily_at":
        # YAML reads 10:30 without quotes as a number: the minutes since midnight.
        if type(value) is int and 0 <= value < 24 * 60:
            value = f"{value // 60:02}:{value % 60:02}"
        if not isinstance(value, str) or not _CLOCK.fullmatch(value):
            wanted = "a time from 00:00 to 23:59"
            raise ConfigError(wrong_kind(f"triggers: {key}", value, wanted, _EXAMPLE))
    else:
        first, last = _TIMES[key]
        if type(value) is not int or not first <= value <= last:
            wanted = f"a whole number from {first} to {last}"
            raise ConfigError(wrong_kind(f"triggers: {key}", value, wanted))
    when = {key: value}
    if (days := options.get("days")) is not None:
        try:
            when["days"] = read_days(days)
        except ValueError as e:
            raise ConfigError(
                f"`triggers: days` of a schedule: {e}; write for example "
                "`days: [mon, thu]` or `days: [5, last]`"
            ) from e
    return when


def is_happening(when: dict[str, Any]) -> bool:
    """Whether ``when`` is something that happens, not a time."""
    return bool(when.get("what"))


def read_wake(options: dict[str, Any]) -> dict[str, Any]:
    """The happening or the time in ``options``; a ConfigError for neither."""
    return read_happening(options) if is_happening(options) else read_when(options)


_TYPED = re.compile(
    r"(?:every\s+(?P<every>\d+)\s*(?P<unit>m|min|minutes?|h|hours?)?"
    r"|hourly\s+(?P<minute>\d+)|daily\s+(?P<clock>\d+:\d+))"
    r"(?:\s+on\s+(?P<days>[a-z0-9]+(?:\s*,\s*[a-z0-9]+)*))?(?=\s|$)",
    re.IGNORECASE,
)


def read_typed(text: str) -> tuple[dict[str, Any], str]:
    """The schedule that ``text`` begins with, as a user types it, and what follows it.

    ``every 30m``, ``every 2h``, ``hourly 15`` or ``daily 09:00``, each also with
    ``on mon,thu`` behind it. Anything else is a ConfigError. A happening
    (``when charging``) is the whole text up to a colon.
    """
    text = text.strip()
    if text.lower().startswith("when "):
        return _typed_happening(text)
    if (found := _TYPED.match(text)) is None:
        raise ConfigError(f"No time is said in {text!r}")
    given: dict[str, Any] = {}
    end = found.end()
    if found["every"]:
        hours = (found["unit"] or "m").lower().startswith("h")
        given["every_minutes"] = int(found["every"]) * (60 if hours else 1)
    elif found["minute"]:
        given["hourly_at"] = int(found["minute"])
    else:
        given["daily_at"] = found["clock"]
    if found["days"]:
        try:
            given["days"] = read_days(found["days"])
        except ValueError:
            # The text begins with "on".
            end = text.lower().rindex("on", 0, found.start("days"))
    return read_when(given), text[end:].strip()


def _typed_happening(text: str) -> tuple[dict[str, Any], str]:
    # The colon of a time of day has no space behind it.
    said, _, rest = f"{text} ".partition(": ")
    try:
        return rule_in(said), rest.strip()
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc


def typed_form(when: dict[str, Any]) -> str:
    """A time as :func:`read_typed` reads it; empty for one it has no words for."""
    if is_happening(when):
        return say(when)
    minutes = when.get("every_minutes")
    if minutes is None and (seconds := when.get("interval")) is not None:
        minutes = seconds / 60 if seconds and seconds % 60 == 0 else None
    if when.get("daily_at"):
        said = f"daily {when['daily_at']}"
    elif when.get("hourly_at") is not None:
        said = f"hourly {when['hourly_at']}"
    elif minutes:
        said = (
            f"every {minutes / 60:g}h" if minutes % 60 == 0 else f"every {minutes:g}m"
        )
    else:
        return ""
    days = ",".join(map(str, when.get("days") or ()))
    return f"{said} on {days}" if days else said


__all__ = ["is_happening", "read_typed", "read_wake", "read_when", "typed_form"]
