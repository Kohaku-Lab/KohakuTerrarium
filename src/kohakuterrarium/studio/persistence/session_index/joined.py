"""Read the session indexes of several folders as one list."""

from typing import Any

from kohakuterrarium.studio.persistence.session_index.store import (
    SessionIndex,
    SessionIndexPage,
    page_of,
)


class JoinedIndex:
    """The listing side of :class:`SessionIndex` over several folders.

    A session name means the first folder that has it, so rows of that name in
    later folders are left out.
    """

    def __init__(self, *indexes: SessionIndex) -> None:
        self._indexes = indexes

    def list(
        self,
        *,
        sort: str = "last_active",
        order: str = "desc",
        limit: int = 20,
        offset: int = 0,
        **query: Any,
    ) -> SessionIndexPage:
        """One page over all folders; ``query`` is that of ``SessionIndex.matching``."""
        limit, offset = max(1, int(limit)), max(0, int(offset))
        rows: list[dict[str, Any]] = []
        taken: set[str] = set()
        for index in self._indexes:
            found = index.matching(reach=limit + offset, **query)
            rows += [row for row in found if row.get("name") not in taken]
            if index is not self._indexes[-1]:
                taken |= index.names()
        return page_of(rows, sort=sort, order=order, limit=limit, offset=offset)

    def location_counts(self) -> dict[tuple[str, str], tuple[int, str]]:
        """Stored sessions and latest ``last_active`` per ``(node_id, pwd)``."""
        out: dict[tuple[str, str], tuple[int, str]] = {}
        for index in self._indexes:
            for key, (count, last_active) in index.location_counts().items():
                total, latest = out.get(key, (0, ""))
                out[key] = (total + count, max(latest, last_active))
        return out


__all__ = ["JoinedIndex"]
