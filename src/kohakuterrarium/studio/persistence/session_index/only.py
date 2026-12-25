"""Which sessions of a list to show, beside its search and its project."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def moment(value: Any) -> float | None:
    """An ISO time as seconds since 1970, one without a zone as UTC; ``None`` for no time."""
    try:
        at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp()


@dataclass(frozen=True)
class Only:
    """Sessions last active from ``since`` on and before ``until``, with one ``creature``.

    Times are seconds since 1970. ``names`` has the only ones to take, ``without`` those to
    leave out.
    """

    since: float | None = None
    until: float | None = None
    creature: str = ""
    without: frozenset[str] = field(default_factory=frozenset)
    names: frozenset[str] | None = None

    def takes(self, row: dict[str, Any]) -> bool:
        """Whether a listed row is one of them."""
        if row.get("name") in self.without:
            return False
        if self.names is not None and row.get("name") not in self.names:
            return False
        if self.creature and self.creature not in (row.get("agents") or ()):
            return False
        if self.since is None and self.until is None:
            return True
        at = moment(row.get("last_active"))
        return at is not None and (self.since or 0) <= at < (self.until or float("inf"))


EVERYTHING = Only()


def choices(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """What a list of ``rows`` can be narrowed to.

    ``oldest`` is when the first of them was last active, ``creatures`` the names in them
    with the number of their sessions, the most frequent first.
    """
    oldest, seen = "", Counter()
    for row in rows:
        seen.update(set(row.get("agents") or ()))
        if at := str(row.get("last_active") or ""):
            oldest = min(oldest or at, at)
    creatures = sorted(seen.items(), key=lambda one: (-one[1], one[0].casefold()))
    return {
        "oldest": oldest or None,
        "creatures": [{"name": name, "count": count} for name, count in creatures],
    }


__all__ = ["EVERYTHING", "Only", "choices", "moment"]
