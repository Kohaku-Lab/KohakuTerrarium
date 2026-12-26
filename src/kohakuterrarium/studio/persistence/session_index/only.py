"""Which sessions of a list to show, beside its search and its project."""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.utils.moment import moment


def is_studios(row: Mapping[str, Any]) -> bool:
    """Whether Studio began the session: a trial, a talk with a keeper, a comparison.

    Such a one is no conversation of the user. The mark in its own metadata says it.
    """
    return bool(row.get("studio"))


@dataclass(frozen=True)
class Only:
    """Sessions last active from ``since`` on and before ``until``, with one ``creature``.

    Times are seconds since 1970. ``names`` has the only ones to take, ``without`` those to
    leave out. Those that Studio began come only with ``studio``. ``earlier`` has machines,
    each with a time before ``since`` from which on its sessions count.
    """

    since: float | None = None
    until: float | None = None
    creature: str = ""
    without: frozenset[str] = field(default_factory=frozenset)
    names: frozenset[str] | None = None
    studio: bool = False
    earlier: tuple[tuple[str, float], ...] = ()

    def takes(self, row: dict[str, Any]) -> bool:
        """Whether a listed row is one of them."""
        if row.get("name") in self.without or (is_studios(row) and not self.studio):
            return False
        if self.names is not None and row.get("name") not in self.names:
            return False
        if self.creature and self.creature not in (row.get("agents") or ()):
            return False
        if self.since is None and self.until is None:
            return True
        at = moment(row.get("last_active"))
        since = dict(self.earlier).get(str(row.get("node_id") or ""), self.since)
        return at is not None and (since or 0) <= at < (self.until or float("inf"))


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


__all__ = ["EVERYTHING", "Only", "choices", "is_studios"]
