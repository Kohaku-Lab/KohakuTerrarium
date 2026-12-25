"""Keyword table of the history index: block text once, with filterable facets."""

from collections.abc import Iterable, Sequence
from typing import Any

from kohakuterrarium.session.search.query import WORDS, storable
from kohakuterrarium.session.vault.library import Vault

TABLE = "history_blocks"
COLUMNS = ["content", "facets"]
_ROUND_LEVELS = (("r", 0), ("s", 4), ("u", 8))


def facet_tokens(group: int, kind: int, tool: int, round_num: int) -> str:
    """The facet text of a row, one token per property a search can filter on."""
    rounds = " ".join(
        f"{name}{max(round_num, 0) >> shift}" for name, shift in _ROUND_LEVELS
    )
    return f"g{group} k{kind} t{tool} {rounds}"


def round_tokens(first: int, last: int) -> list[str]:
    """Tokens that together match exactly the rounds ``first`` to ``last``."""
    out: list[str] = []
    start, stop = max(first, 0), last + 1
    while start < stop:
        # The widest span that begins here and ends inside the range.
        name, shift = next(
            (name, shift)
            for name, shift in reversed(_ROUND_LEVELS)
            if start % (1 << shift) == 0 and start + (1 << shift) <= stop
        )
        out.append(f"{name}{start >> shift}")
        start += 1 << shift
    return out


class KeywordTable:
    """Rows of ``(text, facets, metadata)`` ranked by keyword relevance."""

    def __init__(self, vault: Any) -> None:
        self._vault = vault
        vault.enable_auto_pack()

    @classmethod
    def of(cls, file: Vault) -> "KeywordTable":
        """The table in an open file."""
        return cls(file.text(TABLE, list(COLUMNS), words=WORDS))

    def insert(self, rows: Sequence[tuple[str, str, dict]]) -> list[int]:
        """Add rows in one transaction and return their ids, ascending."""
        return self._vault.insert_many(
            [
                ({"content": storable(text), "facets": facets}, meta)
                for text, facets, meta in rows
            ]
        )

    def add_end_mark(self) -> int:
        """Add a row no search finds, so ids of deleted rows are not used again."""
        return self._vault.insert({"content": "", "facets": ""}, {})

    def get(self, row_id: int) -> tuple[str, dict] | None:
        """The text and metadata of a row, or None when it is gone."""
        if not self._vault.exists(row_id):
            return None
        texts, meta = self._vault.get_by_id(row_id)
        return texts["content"], meta

    def read(self, first: int, stop: int) -> list[tuple[int, str, dict]]:
        """The rows with ids from ``first`` up to ``stop``, ascending."""
        rows = ((row_id, self.get(row_id)) for row_id in range(first, stop))
        return [(row_id, *row) for row_id, row in rows if row is not None and row[1]]

    def search(
        self,
        words: str,
        k: int,
        rows_end: int,
        *,
        only: Iterable[str] = (),
        without: Iterable[str] = (),
    ) -> list[tuple[int, float]]:
        """``(row id, score)`` of the best rows up to ``rows_end``, best first.

        A row must carry a token of ``only`` (when given) and none of
        ``without``. Left-out tokens do not change the ranking of the rest.
        """
        query = f"{{content}} : ({words})"
        if required := _any_of(only):
            query = f"({query}) AND ({required})"
        if excluded := _any_of(without):
            query = f"({query}) NOT ({excluded})"
        limit = k
        while True:
            found = self._vault.search(query, k=limit, escape=False)
            kept = [(row_id, score) for row_id, score, _ in found if row_id <= rows_end]
            # Rows of an unfinished step take places only until it ends.
            if len(kept) >= k or len(found) < limit:
                return kept[:k]
            limit *= 2

    def delete(self, row_ids: Iterable[int]) -> None:
        """Delete rows by id."""
        for row_id in row_ids:
            self._vault.delete(row_id)

    def clear(self) -> None:
        """Delete every row at once."""
        self._vault.clear()


def _any_of(tokens: Iterable[str]) -> str:
    names = " OR ".join(f'"{token}"' for token in tokens)
    return f"{{facets}} : ({names})" if names else ""
