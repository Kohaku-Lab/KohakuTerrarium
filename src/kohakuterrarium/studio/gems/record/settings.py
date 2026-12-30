"""The settings of one Gem, and what each may hold."""

import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Callable
from zoneinfo import ZoneInfo

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.profiles.compaction.length import USUAL_LENGTH
from kohakuterrarium.utils.timing.happenings import read_rule

RHYTHMS = ("day", "patrol", "steady")
IDEAS = ("branch", "in_place")
CLOCK_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


@dataclass
class GemSettings:
    """Everything the user can set; every limit is a number here, none is fixed."""

    # "day": a day of its own. "patrol": looks at fixed times. "steady": one thing after another.
    rhythm: str = "day"
    # Own times of day; empty means those of the rhythm.
    slots: list[str] = field(default_factory=list)
    # Rules of ``utils/timing/happenings.py``: what wakes it when it happens on a device.
    wakes_on: list[dict[str, Any]] = field(default_factory=list)
    # IANA name; empty means the time zone of this computer.
    timezone: str = ""
    steady_minutes: float = 60
    # Where changes go that the Gem thought of itself; told in the prompt.
    own_ideas: str = "branch"
    # Whether it has a browser, wherever there is one, and the place of the computer it
    # works at; empty: those of the general settings, if any.
    browser: bool = True
    computer: str = ""
    # The creature of a session it starts without naming one; empty: its own kind.
    worker: str = ""
    # Whether the app of the user shows a notification for a result.
    app_notices: bool = True
    # Whether it remembers earlier things, with the plugin Agentic Memory of kt-biome,
    # which asks a model beside it when something new reached it.
    remembers: bool = False
    # Whether it may end an answer with a sticker, when there is a pack.
    stickers: bool = True
    # Between these a result waits; it rings when they are over.
    quiet_from: str = "22:00"
    quiet_to: str = "08:00"
    # 0 leaves questions open for ever.
    unanswered_minutes: float = 30
    collect_seconds: float = 10
    calm_wakes_per_hour: int = 6
    longest_collect_seconds: float = 300
    merge_minutes: float = 15
    retry_minutes: list[float] = field(default_factory=lambda: [5, 30, 120])
    longest_turn_hours: float = 12
    unopened_results: int = 3
    keep_done_days: float = 14
    quote_chars: int = 600
    # How many tokens its conversation may have, with whatever model; 0 is all that its
    # model holds, and ``USUAL_LENGTH`` what nobody has chosen. A context that is chosen
    # with a model is this number.
    compact_at: int = USUAL_LENGTH

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, saved: Any) -> "GemSettings":
        """Settings from a file; a value that makes no sense keeps its default."""
        settings = cls()
        for name, value in (saved if isinstance(saved, dict) else {}).items():
            if name in _CHECKS and _CHECKS[name](value):
                setattr(settings, name, _kept(name, value))
        return settings

    def join_context(self, context: int) -> None:
        """Take over a context that stood beside this length in a saved model."""
        if self.compact_at in (0, USUAL_LENGTH):
            self.compact_at = context
        self.compact_at = max(self.compact_at, context)

    def change(self, values: dict[str, Any]) -> None:
        """Take over ``values``, all of them or none."""
        for name, value in values.items():
            if name not in _CHECKS:
                raise InvalidRequestError(f"A Gems has no setting {name!r}")
            if not _CHECKS[name](value):
                raise InvalidRequestError(f"{value!r} does not fit {name!r}")
        for name, value in values.items():
            setattr(self, name, _kept(name, value))


def _kept(name: str, value: Any) -> Any:
    return [read_rule(rule) for rule in value] if name == "wakes_on" else value


def _is_rule(value: Any) -> bool:
    try:
        return bool(read_rule(value))
    except (AttributeError, ValueError):
        return False


def is_clock_time(value: Any) -> bool:
    return isinstance(value, str) and CLOCK_TIME.fullmatch(value) is not None


def _number(low: float, high: float) -> Callable[[Any], bool]:
    def check(value: Any) -> bool:
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and low <= value <= high
        )

    return check


def _whole(low: int, high: int) -> Callable[[Any], bool]:
    fits = _number(low, high)
    return lambda value: fits(value) and value == int(value)


def _one_of(choices: tuple[str, ...]) -> Callable[[Any], bool]:
    return lambda value: value in choices


def _is_zone(value: Any) -> bool:
    if value == "":
        return True
    try:
        ZoneInfo(value)
    except (KeyError, OSError, TypeError, ValueError):
        return False
    return True


def _all(check: Callable[[Any], bool]) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, list) and all(map(check, value))


_YEAR_MINUTES = 366 * 24 * 60
_CHECKS: dict[str, Callable[[Any], bool]] = {
    "rhythm": _one_of(RHYTHMS),
    "slots": _all(is_clock_time),
    "wakes_on": _all(_is_rule),
    "timezone": _is_zone,
    "steady_minutes": _number(1, _YEAR_MINUTES),
    "own_ideas": _one_of(IDEAS),
    "browser": lambda value: isinstance(value, bool),
    "computer": lambda value: isinstance(value, str),
    "worker": lambda value: isinstance(value, str),
    "app_notices": lambda value: isinstance(value, bool),
    "remembers": lambda value: isinstance(value, bool),
    "stickers": lambda value: isinstance(value, bool),
    "quiet_from": is_clock_time,
    "quiet_to": is_clock_time,
    "unanswered_minutes": _number(0, _YEAR_MINUTES),
    "collect_seconds": _number(0, 86400),
    "calm_wakes_per_hour": _number(1, 100000),
    "longest_collect_seconds": _number(0, 86400),
    "merge_minutes": _number(0, 720),
    "retry_minutes": _all(_number(0.1, _YEAR_MINUTES)),
    "longest_turn_hours": _number(0.01, 1000),
    "unopened_results": _number(1, 100000),
    "keep_done_days": _number(0, 100000),
    "quote_chars": _number(50, 100000),
    "compact_at": _whole(0, 100_000_000),
}
assert set(_CHECKS) == {f.name for f in fields(GemSettings)}


__all__ = ["GemSettings", "IDEAS", "RHYTHMS", "is_clock_time"]
