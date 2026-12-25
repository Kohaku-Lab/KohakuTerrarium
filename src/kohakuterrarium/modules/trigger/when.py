"""When a schedule fires, as a config or a creature writes it."""

import re
from typing import Any

from kohakuterrarium.core.config.check.creature import TRIGGERS_WITH_NEEDS
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.days import read_days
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


__all__ = ["read_when"]
