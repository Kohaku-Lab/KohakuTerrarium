"""Something that happened outside KT, and the rules that say which of it counts.

A rule is ``{"what": "tag"}``, with ``which`` for one of that kind, ``between`` for some
hours of a day (``["18:00", "06:00"]``) and ``days`` (see :mod:`kohakuterrarium.utils.days`).
In words it is ``when tag desk between 18:00-06:00 on mon,thu``.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Any

from kohakuterrarium.utils.days import falls_on, read_days

MOST_CHARS = 100
_WHAT = re.compile(r"[a-z][a-z0-9_-]{0,39}")
_CLOCK = r"(?:[01]?\d|2[0-3]):[0-5]\d"
_DAY_WORDS = r"[a-z0-9]+(?:(?:\s*,\s*|\s+)[a-z0-9]+)*"
_WORDS = re.compile(
    r"when\s+(?P<what>(?!(?:on|between)\b)[a-z][a-z0-9_-]*)"
    r'(?:\s+(?:"(?P<quoted>[^"]+)"|(?P<which>(?!between\s|on\s).+?)))?'
    rf"(?:\s+between\s+(?P<start>{_CLOCK})\s*-\s*(?P<end>{_CLOCK}))?"
    rf"(?:\s+on\s+(?P<days>{_DAY_WORDS}))?",
    re.IGNORECASE,
)
_NEEDS_QUOTES = re.compile(r"(?:^|\s)(?:between|on)(?:\s|$)", re.IGNORECASE)


@dataclass(frozen=True)
class Happening:
    """One thing that happened ``at`` a time: ``source`` is the device that says so,
    ``what`` its kind and ``which`` the one of that kind."""

    source: str
    what: str
    at: float
    which: str = ""

    def said(self, zone: tzinfo | None = None) -> str:
        """What happened, when and where, for a model."""
        named = f'{self.what} "{self.which}"' if self.which else self.what
        moment = datetime.fromtimestamp(self.at, zone)
        return f"{named} at {moment:%Y-%m-%d %H:%M}, told by {self.source}"


def read_rule(given: dict[str, Any]) -> dict[str, Any]:
    """The rule in ``given``, whose other keys are left out; a ``ValueError`` says what is
    wrong with it."""
    what = str(given.get("what") or "").strip().lower()
    if not _WHAT.fullmatch(what):
        raise ValueError(f"`what` is one word, such as charging or tag, not {what!r}")
    rule: dict[str, Any] = {"what": what}
    if which := " ".join(str(given.get("which") or "").split()):
        if len(which) > MOST_CHARS or '"' in which:
            raise ValueError(f"`which` has up to {MOST_CHARS} letters and no quotes")
        rule["which"] = which
    if between := given.get("between"):
        start, end = _hours(between)
        if start != end:
            rule["between"] = [start, end]
    if days := given.get("days"):
        rule["days"] = read_days(days)
    return rule


def _hours(between: Any) -> tuple[str, str]:
    """The first and the last time of day of ``between``, both as ``hh:mm``."""
    if isinstance(between, str):
        between = [part.strip() for part in between.split("-")]
    fits = isinstance(between, (list, tuple)) and len(between) == 2
    if not fits or not all(_is_clock(one) for one in between):
        raise ValueError(
            f"`between` is two times of day, such as ['18:00', '06:00'], not {between!r}"
        )
    start, end = (_two_digits(one) for one in between)
    return start, end


def _is_clock(value: Any) -> bool:
    # YAML reads 10:30 without quotes as the minutes since midnight.
    if type(value) is int:
        return 0 <= value < 24 * 60
    return isinstance(value, str) and re.fullmatch(_CLOCK, value) is not None


def _two_digits(value: Any) -> str:
    if isinstance(value, int):
        return f"{value // 60:02}:{value % 60:02}"
    return value.zfill(5)


def in_hours(shown: str, start: str, end: str) -> bool:
    """Whether a clock that shows ``shown`` is in the daily window; an empty one holds
    nothing."""
    if start <= end:
        return start <= shown < end
    return shown >= start or shown < end


def fits(rule: dict[str, Any], happening: Happening, zone: tzinfo | None) -> bool:
    """Whether ``rule`` means this one, by the clock of ``zone``; None is this computer's.

    The hours after midnight belong to the day on which their window began.
    """
    if rule["what"] != happening.what:
        return False
    if (which := rule.get("which")) and which.casefold() != happening.which.casefold():
        return False
    moment = datetime.fromtimestamp(happening.at, zone)
    shown, day = f"{moment:%H:%M}", moment.date()
    if between := rule.get("between"):
        if not in_hours(shown, *between):
            return False
        if between[0] > between[1] and shown < between[1]:
            day -= timedelta(days=1)
    return not rule.get("days") or falls_on(day, rule["days"])


def rule_in(text: str) -> dict[str, Any]:
    """The rule in words (see above); a ``ValueError`` for anything else."""
    found = _WORDS.fullmatch(text.strip())
    if found is None:
        raise ValueError(f"{text!r} does not say what happens")
    return read_rule(
        {
            "what": found["what"],
            "which": found["quoted"] or found["which"],
            "between": found["start"] and [found["start"], found["end"]],
            "days": found["days"],
        }
    )


def rules_in(text: str) -> list[dict[str, Any]]:
    """Several rules in words, with a semicolon or a new line between them."""
    return [rule_in(one) for one in re.split(r"[;；\n]", text) if one.strip()]


def say(rule: dict[str, Any]) -> str:
    """A rule in the words that :func:`rule_in` reads."""
    said = f"when {rule['what']}"
    if which := rule.get("which"):
        said += f' "{which}"' if _NEEDS_QUOTES.search(which) else f" {which}"
    if between := rule.get("between"):
        said += f" between {'-'.join(between)}"
    if days := rule.get("days"):
        said += f" on {','.join(map(str, days))}"
    return said


__all__ = [
    "Happening",
    "MOST_CHARS",
    "fits",
    "in_hours",
    "read_rule",
    "rule_in",
    "rules_in",
    "say",
]
