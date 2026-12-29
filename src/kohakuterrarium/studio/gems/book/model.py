"""One line of the book about the user, and one page."""

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from kohakuterrarium.errors import InvalidRequestError

# The page that says who the user is; what stands there is always in view.
PORTRAIT = "portrait"
TEXT_CHARS = 600
TITLE_CHARS = 60
# So many days before its date a line is brought up, unless it says another number.
AHEAD_DAYS = 5
_LEAP = 2000


@dataclass
class Line:
    """What is known, since when, by whom and from which conversation.

    ``by`` is ``{id, name}`` of a Gems, None for the user; ``source`` is the session,
    ``{path, name, title}``, or None. ``due`` is a day, ``YYYY-MM-DD``, or ``MM-DD`` for every year.
    ``before`` has what the line said earlier, oldest first; ``removed`` is when it was
    taken out, and ``removed_by`` who did.
    """

    id: str
    text: str
    at: float
    by: dict[str, str] | None = None
    source: dict[str, str] | None = None
    due: str = ""
    ahead: int = AHEAD_DAYS
    before: list[dict[str, Any]] = field(default_factory=list)
    removed: float | None = None
    removed_by: dict[str, str] | None = None

    def next_due(self, today: date) -> date | None:
        """The day it speaks of, today or later; None for none and for one that is over."""
        if not self.due:
            return None
        if len(self.due) == 10:
            day = date.fromisoformat(self.due)
            return day if day >= today else None
        for year in (today.year, today.year + 1):
            if (day := _in_year(self.due, year)) >= today:
                return day
        return None


@dataclass
class Page:
    """One subject. ``title`` is empty for the portrait, which each reader names itself."""

    id: str
    title: str = ""
    lines: list[Line] = field(default_factory=list)

    @property
    def shown(self) -> list[Line]:
        return [line for line in self.lines if line.removed is None]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, saved: dict[str, Any]) -> "Page":
        known = Line.__dataclass_fields__
        lines = [
            Line(**{key: value for key, value in one.items() if key in known})
            for one in saved.get("lines") or []
        ]
        return cls(str(saved["id"]), str(saved.get("title") or ""), lines)


def _in_year(due: str, year: int) -> date:
    """The day ``MM-DD`` of a year; the 29th of February is the 28th where there is none."""
    day = date.fromisoformat(f"{_LEAP}-{due}")
    try:
        return day.replace(year=year)
    except ValueError:
        return (day - timedelta(days=1)).replace(year=year)


def checked_due(value: Any) -> str:
    """The day that somebody wrote; empty and ``none`` are no day."""
    said = str(value or "").strip()
    if said.lower() in ("", "none"):
        return ""
    try:
        if len(said) == 5:
            return date.fromisoformat(f"{_LEAP}-{said}").strftime("%m-%d")
        return date.fromisoformat(said).isoformat()
    except ValueError:
        raise InvalidRequestError(
            f"due {said!r} is no day; write '2027-01-03', or '01-03' for every year"
        ) from None


def checked_text(value: Any) -> str:
    said = " ".join(str(value or "").split())
    if not said:
        raise InvalidRequestError("A line of the book needs a text")
    if len(said) > TEXT_CHARS:
        raise InvalidRequestError(
            f"A line of the book has {TEXT_CHARS} characters at most; write several"
        )
    return said


def checked_title(value: Any) -> str:
    said = " ".join(str(value or "").split())
    if not said:
        raise InvalidRequestError("A page of the book needs a title")
    return said[:TITLE_CHARS]


__all__ = [
    "AHEAD_DAYS",
    "PORTRAIT",
    "Line",
    "Page",
    "checked_due",
    "checked_text",
    "checked_title",
]
