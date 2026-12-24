"""A table between letting go of its file and having it open again."""

import threading
from collections.abc import Iterator, Mapping
from contextlib import AbstractContextManager, nullcontext
from typing import Any

# How long a read waits for the file to be open again.
WAIT_SECONDS = 10.0


def _key(key: Any) -> bytes:
    return key.encode() if isinstance(key, str) else bytes(key)


class UnopenedTable:
    """Stands for a KVault table whose file is being opened anew.

    ``rows`` are those that wait to be written; they can be read and put. Anything
    else waits for the table, and fails with ``failure`` when it did not open.
    """

    def __init__(self, rows: Mapping[bytes, Any]) -> None:
        self.rows = dict(rows)
        self._decided = threading.Event()
        self._table: Any = None
        self._failure: Exception = OSError("the session file is not open")

    def opened(self, table: Any) -> None:
        """``table`` takes over, with the rows in it."""
        self._table = table
        self._decided.set()

    def failed(self, error: Exception) -> None:
        """The file did not open."""
        self._failure = error
        self._decided.set()

    def _there(self) -> Any:
        self._decided.wait(WAIT_SECONDS)
        if self._table is None:
            raise self._failure
        return self._table

    def __getattr__(self, name: str) -> Any:
        if name == "raw" or name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._there(), name)

    def put(self, key: Any, value: Any) -> None:
        self.rows[_key(key)] = value

    def lock_cache(self) -> AbstractContextManager:
        return nullcontext()

    def enable_cache(self, **_options: Any) -> None:
        """Its rows are in memory already."""

    def flush_cache(self) -> int:
        """Nothing can be written now."""
        raise self._failure

    def close(self) -> None:
        """There is nothing to release."""

    def __getitem__(self, key: Any) -> Any:
        found = _key(key)
        return self.rows[found] if found in self.rows else self._there()[key]

    def get(self, key: Any, default: Any = None) -> Any:
        found = _key(key)
        return (
            self.rows[found] if found in self.rows else self._there().get(key, default)
        )

    def __contains__(self, key: Any) -> bool:
        found = _key(key)
        return found in self.rows or key in self._there()

    def __len__(self) -> int:
        return len(self._there())

    def __iter__(self) -> Iterator[Any]:
        return iter(self._there())
