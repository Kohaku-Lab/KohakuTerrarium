"""Tables of the former memory index: count them, reuse their vectors, remove them.

That index kept text in ``memory_fts`` and one ``memory_vec_<n>d`` table per
vector size, with its cursors in ``memory_state`` under each agent's name.
"""

import hashlib
import re
import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np
from kohakuvault import TextVault, VectorKVault

from kohakuterrarium.session.vault.io import key_text, scan_keys

REMOVED_KEY = "index:previous_removed"
_STATE_KEY = re.compile(
    r"(.*):(?:cursor:(?:keywords|vectors:\d+)(?::(?:pending|revision))?"
    r"|indexed_(?:events|keywords|vectors:\d+)|generation)\Z",
    re.S,
)
_VECTOR_KEY = re.compile(r".*:(?:cursor:|indexed_)vectors:(\d+)", re.S)
_VECTOR_TABLE = re.compile(r"memory_vec_\d+d\Z")
_CHUNK_TABLE = re.compile(r"_(?:chunks|vector_chunks\d+|metadatachunks\d+)\Z")
_DIMENSIONS_KEY = "vec_dimensions"
# A table up to this size is emptied in one step, a larger one row by row.
_CLEAR_ROWS = 2_000


def text_digest(text: str) -> bytes:
    """A short key for one block text."""
    return hashlib.sha256(text.encode("utf-8", "replace")).digest()[:16]


def release_vector_space(db: sqlite3.Connection) -> None:
    """Give back what emptied vector tables still hold, as if newly created.

    The vector extension keeps the chunks of deleted rows. ``db`` must have
    the file to itself.
    """
    names = [name for (name,) in db.execute("SELECT name FROM sqlite_master")]
    for table in filter(_VECTOR_TABLE.match, names):
        if db.execute(f'SELECT 1 FROM "{table}_rowids" LIMIT 1').fetchone():
            continue
        for name in names:
            if name.startswith(f"{table}_") and _CHUNK_TABLE.search(name):
                db.execute(f'DELETE FROM "{name}"')
        db.execute("DELETE FROM sqlite_sequence WHERE name = ?", (f"{table}_chunks",))
    db.commit()


class PreviousIndex:
    """The former index of one session file; every method blocks."""

    def __init__(self, resources: Any, path: str, state: Any) -> None:
        self._resources = resources
        self._path = path
        self._state = state
        self._handles: dict[str, Any] = {}
        # Text digest -> vector row id, for the size being reused.
        self._known: dict[bytes, int] | None = None
        self._unread: list[int] = []
        self._keys = self._find_keys()

    def _find_keys(self) -> list[str]:
        if self._state.get(REMOVED_KEY):
            return []
        keys = [key_text(key) for key in scan_keys(self._state)]
        return [k for k in keys if k == _DIMENSIONS_KEY or _STATE_KEY.match(k)]

    @property
    def exists(self) -> bool:
        """Whether the session file still holds the former index."""
        return bool(self._keys)

    @property
    def names(self) -> list[str]:
        """The agents it has a cursor for."""
        return sorted({m[1] for key in self._keys if (m := _STATE_KEY.match(key))})

    @property
    def dimensions(self) -> list[int]:
        """The vector sizes it has a table for."""
        sizes = {int(m[1]) for key in self._keys if (m := _VECTOR_KEY.match(key))}
        if _DIMENSIONS_KEY in self._keys:
            sizes.add(int(self._state.get(_DIMENSIONS_KEY) or 0))
        return sorted(sizes - {0})

    def _open(self, factory: Any, table: str, **options: Any) -> Any:
        handle = self._handles.get(f"{factory.__name__}:{table}")
        if handle is None:
            handle = self._resources.open(factory, self._path, table=table, **options)
            handle.enable_auto_pack()
            self._handles[f"{factory.__name__}:{table}"] = handle
        return handle

    def _texts(self) -> Any:
        return self._open(TextVault, "memory_fts")

    def _vectors(self, size: int) -> Any:
        return self._open(VectorKVault, f"memory_vec_{size}d", dimensions=size)

    def _vector_rows(self, size: int) -> Any:
        """The same table, for listing and clearing its rows."""
        self._vectors(size)
        return self._open(TextVault, f"memory_vec_{size}d")

    def counts(self) -> tuple[int, int]:
        """``(text rows, vector rows)`` still stored."""
        if not self.exists:
            return 0, 0
        vectors = sum(self._vectors(size).count() for size in self.dimensions)
        return self._texts().count(), vectors

    def agents(self) -> Iterable[str]:
        """Names of the agents its rows were recorded for."""
        if not self.exists:
            return
        texts = self._texts()
        tables = [(texts, texts)]
        for size in self.dimensions:
            tables.append((self._vector_rows(size), self._vectors(size)))
        for listing, rows in tables:
            for row_id in listing.keys(limit=listing.count()):
                _, meta = rows.get_by_id(row_id)
                if isinstance(meta, dict) and meta.get("agent"):
                    yield meta["agent"]

    def prepare_reuse(self, size: int, limit: int) -> bool:
        """Read which texts already have a vector; True while more are unread."""
        if self._known is None:
            self._known = {}
            if self.exists and size in self.dimensions:
                table = self._vector_rows(size)
                self._unread = list(table.keys(limit=table.count()))
        step, self._unread = self._unread[:limit], self._unread[limit:]
        for row_id in step:
            _, meta = self._vectors(size).get_by_id(row_id)
            if isinstance(meta, dict) and isinstance(meta.get("content"), str):
                self._known[text_digest(meta["content"])] = row_id
        return bool(self._unread)

    def reuse(self, size: int, texts: Sequence[str]) -> list[np.ndarray | None]:
        """The stored vector of each text, or None where there is none."""
        known = self._known or {}
        rows = [known.get(text_digest(text)) for text in texts]
        return [None if row is None else self._vector(size, row) for row in rows]

    def _vector(self, size: int, row_id: int) -> np.ndarray | None:
        """One stored vector, or None when another writer removed it."""
        table = self._vectors(size)
        return table.get_by_id(row_id)[0] if table.exists(row_id) else None

    def remove_vectors(self) -> None:
        """Delete the vectors at once."""
        if not self.exists:
            return
        for size in self.dimensions:
            rows = self._vector_rows(size)
            if rows.count():
                rows.clear()

    def remove_step(self, limit: int | None = None, *, vectors: bool = True) -> bool:
        """Delete stored rows, at most ``limit`` of a large text table.

        ``vectors=False`` leaves the vectors for :meth:`reuse`. Returns True
        while more remain to be deleted.
        """
        if not self.exists:
            return False
        if vectors:
            self.remove_vectors()
        texts = self._texts()
        count = texts.count()
        if count and (limit is None or count <= _CLEAR_ROWS):
            texts.clear()
        elif count:
            for row_id in texts.keys(limit=limit):
                texts.delete(row_id)
            return True
        if vectors:
            self._forget()
        return False

    def _forget(self) -> None:
        """Remove the cursors of an index whose rows are gone."""
        self._close()
        self._state[REMOVED_KEY] = True
        for key in self._keys:
            self._state.delete(key)
        self._keys = []

    def _close(self) -> None:
        for handle in self._handles.values():
            self._resources.drop(handle)
        self._handles.clear()
        self._known, self._unread = None, []
