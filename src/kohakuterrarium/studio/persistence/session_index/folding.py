"""List a session that was merged into another one under that one."""

from collections.abc import Iterable
from typing import Any

Row = dict[str, Any]
Place = tuple[str, str]

# Where the sessions a listed row stands for were, for project filters and counts.
PLACES = "_places"


def fold(rows: Iterable[Row], every: Iterable[Row]) -> list[Row]:
    """``rows`` with each merged session replaced by the one it went into, once.

    ``every`` is all rows of the index. A session whose successor is not among
    them is listed itself. The first row of several for one session gives the score.
    """
    by_name = {str(row.get("name") or ""): row for row in every}
    homes = {name: _home_of(name, by_name) for name in by_name}
    places: dict[str, list[Place]] = {}
    for name, row in by_name.items():
        places.setdefault(homes[name], []).append(_place_of(row))
    listed: dict[str, Row] = {}
    for row in rows:
        name = str(row.get("name") or "")
        home = homes.get(name, name)
        if home not in listed:
            shown = row if home == name else by_name[home]
            score = {key: row[key] for key in ("_fts_score",) if key in row}
            where = places.get(home) or [_place_of(row)]
            listed[home] = {**shown, **score, PLACES: where}
    return list(listed.values())


def merged_under(name: str, every: Iterable[Row]) -> list[Row]:
    """The sessions that are listed under session ``name``, those active last first."""
    by_name = {str(row.get("name") or ""): row for row in every}
    found = [
        row
        for other, row in by_name.items()
        if other != name and _home_of(other, by_name) == name
    ]
    return sorted(found, key=lambda row: row.get("last_active") or "", reverse=True)


def places_of(row: Row) -> list[Place]:
    """Every ``(node_id, pwd)`` a listed row stands for."""
    return row.get(PLACES) or [_place_of(row)]


def _place_of(row: Row) -> Place:
    return str(row.get("node_id") or ""), str(row.get("pwd") or "")


def _home_of(name: str, by_name: dict[str, Row]) -> str:
    """The session at the end of the merges of ``name``; itself when they form a loop."""
    seen = [name]
    while (following := by_name[seen[-1]].get("merged_into")) in by_name:
        if following in seen:
            return name
        seen.append(following)
    return seen[-1]


__all__ = ["PLACES", "fold", "merged_under", "places_of"]
