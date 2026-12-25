"""Vectors that a session file holds, read for the index kept beside it."""

from collections.abc import Iterator
from itertools import islice
from pathlib import Path
from typing import Any

import numpy as np

from kohakuterrarium.session.search.query import WORDS
from kohakuterrarium.session.search.tables import keywords as keyword_table
from kohakuterrarium.session.search.tables.keywords import KeywordTable
from kohakuterrarium.session.search.tables.previous import (
    PreviousIndex,
    text_digest,
)
from kohakuterrarium.session.search.tables.state import IndexState
from kohakuterrarium.session.search.tables.stored_vectors import TABLE as VECTORS
from kohakuterrarium.session.search.tables.vectors import VectorTable
from kohakuterrarium.session.vault.library import TextVault
from kohakuterrarium.session.vault.read import open_read_table_or_absent, read_uri


class VectorsInside:
    """What :class:`PreviousIndex` gives, of an index that stays where it is.

    The vectors are those of the model a session file was indexed with last, in the
    present layout or the former one. Nothing here writes; every method blocks.
    """

    # It holds nothing that the index beside the file would have to remove.
    exists = False

    def __init__(
        self, resources: Any, session: Path, state_table: str, *, still: bool = True
    ) -> None:
        self._resources = resources
        self._session = session
        # Whether nobody here writes to the file, so that it leaves no files beside it.
        self._still = still
        state = self._table(state_table)
        self._index = IndexState(state)
        self._packs = VectorTable(self._table(VECTORS))
        self._space = self._packs.active()
        self._former = PreviousIndex(resources, read_uri(session, still), state)
        # Text digest -> its vector and scale, for the size being reused.
        self._known: dict[bytes, tuple[np.ndarray, float]] | None = None
        self._unread: Iterator[tuple[int, np.ndarray, float]] = iter(())
        self._texts: KeywordTable | None = None

    def _table(self, name: str) -> Any:
        return self._resources.open(
            open_read_table_or_absent, self._session, name, snapshot=self._still
        )

    @property
    def dimensions(self) -> list[int]:
        """The vector sizes there are."""
        sizes = set(self._former.dimensions)
        if self._space and self._space["vectors"]:
            sizes.add(self._space["dimensions"])
        return sorted(sizes)

    def _has_packs(self, size: int) -> bool:
        space = self._space
        return bool(space and space["vectors"]) and space["dimensions"] == size

    def prepare_reuse(self, size: int, limit: int) -> bool:
        """Read which texts already have a vector; True while more are unread."""
        if not self._has_packs(size):
            return self._former.prepare_reuse(size, limit)
        if self._known is None:
            self._known = {}
            self._unread = self._packs.vectors(self._space)
            texts = self._resources.open(
                TextVault,
                read_uri(self._session, self._still),
                table=keyword_table.TABLE,
                columns=list(keyword_table.COLUMNS),
                words=WORDS,
            )
            self._texts = KeywordTable(texts)
        step = list(islice(self._unread, limit))
        for row_id, data, scale in step:
            if (row := self._texts.get(row_id)) is not None:
                self._known[text_digest(row[0])] = data, scale
        return len(step) == limit

    def reuse(self, size: int, texts: list[str]) -> list[np.ndarray | None]:
        """The stored vector of each text, or None where there is none."""
        if not self._has_packs(size):
            return self._former.reuse(size, texts)
        known = self._known or {}
        found = [known.get(text_digest(text)) for text in texts]
        return [one and one[0].astype(np.float32) * one[1] for one in found]

    def stats(self) -> dict[str, Any]:
        """Whether the session file has an index, how many vectors, and their size."""
        if current := self._index.refresh():
            space = self._space or {}
            vectors, size = space.get("vectors", 0), space.get("dimensions", 0)
        else:
            vectors = self._former.vector_count()
            size = max(self._former.dimensions, default=0)
        indexed = current or self._former.exists
        return {"indexed": indexed, "vec_blocks": vectors, "dimensions": size}

    def agents(self) -> tuple[str, ...]:
        """None: its rows are not those of the index beside the file."""
        return ()

    def remove_step(self, limit: int | None = None, *, vectors: bool = True) -> bool:
        """Nothing is removed; False, for nothing remains to be."""
        return False


__all__ = ["VectorsInside"]
