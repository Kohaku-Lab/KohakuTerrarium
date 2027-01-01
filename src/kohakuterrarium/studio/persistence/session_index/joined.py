"""Read the session indexes of several folders as one list."""

from collections.abc import Collection, Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.persistence.session_index.only import EVERYTHING, Only
from kohakuterrarium.studio.persistence.session_index.store import (
    Counts,
    SessionIndex,
    SessionIndexPage,
    count_locations,
    page_of,
)


class JoinedIndex:
    """The listing side of :class:`SessionIndex` over several folders.

    Each part is an index and the owner whose sessions it shows, ``None`` for all.
    A session name means the first folder that has it, so rows of that name in
    later folders are left out.
    """

    def __init__(self, *parts: tuple[SessionIndex, str | None]) -> None:
        self._parts = parts

    def placed(self, **query: Any) -> list[tuple[SessionIndex, dict[str, Any]]]:
        """The rows of :meth:`matching`, each with the index it is from."""
        rows: list[tuple[SessionIndex, dict[str, Any]]] = []
        taken: set[str] = set()
        for index, owner in self._parts:
            rows += [
                (index, row)
                for row in index.matching(**query)
                if row.get("name") not in taken
                and (owner is None or owner in (row.get("owners") or ()))
            ]
            if index is not self._parts[-1][0]:
                taken |= index.names()
        return rows

    def rows(self) -> Iterator[dict[str, Any]]:
        """The stored rows of every folder."""
        for index, _ in self._parts:
            yield from index.rows()

    def any_merged(self, names: Collection[str]) -> bool:
        """Whether one of ``names`` was merged into another session, or removed from one."""
        return any(index.any_merged(names) for index, _ in self._parts)

    def removed_under(
        self, names: Collection[str]
    ) -> list[tuple[Path, dict[str, Any]]]:
        """As :meth:`SessionIndex.removed_under`; a team is in one folder."""
        found = (index.removed_under(names) for index, _ in self._parts)
        return next(filter(None, found), [])

    def matching(self, **query: Any) -> list[dict[str, Any]]:
        """Stored rows of every folder that ``query`` selects and this list shows."""
        return [row for _, row in self.placed(**query)]

    def list(
        self,
        *,
        sort: str = "last_active",
        order: str = "desc",
        limit: int = 20,
        offset: int = 0,
        first: Collection[str] = (),
        **query: Any,
    ) -> SessionIndexPage:
        """One page over all folders; ``query`` is that of ``SessionIndex.matching``."""
        limit, offset = max(1, int(limit)), max(0, int(offset))
        rows = self.matching(reach=limit + offset, **query)
        search = query.get("search") or ""
        return page_of(
            rows,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
            search=search,
            first=first,
        )

    def count(self) -> int:
        """How many rows it lists at most."""
        return sum(index.count() for index, _ in self._parts)

    @property
    def folders(self) -> tuple[Path, ...]:
        """The session folders it lists."""
        return tuple(folder for index, _ in self._parts for folder in index.folders)

    def shown_stamp(self) -> tuple[int, ...]:
        """The stamps of the folders, whoever the sessions belong to."""
        return tuple(one for index, _ in self._parts for one in index.shown_stamp())

    @property
    def revisions(self) -> tuple[int, ...]:
        """Other numbers after any change of a row in one of the folders."""
        return tuple(index.revision for index, _ in self._parts)

    def location_counts(self, only: Only = EVERYTHING) -> Counts:
        """Those of :meth:`SessionIndex.location_counts` over all folders."""
        return count_locations(self.matching(only=only))


def as_one_index(*parts: tuple[SessionIndex, str | None]) -> SessionIndex | JoinedIndex:
    """``parts`` as :class:`JoinedIndex` takes them, read as one list."""
    if len(parts) == 1 and parts[0][1] is None:
        return parts[0][0]
    return JoinedIndex(*parts)


__all__ = ["JoinedIndex", "as_one_index"]
