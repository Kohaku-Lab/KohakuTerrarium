"""A table between letting go of its file and having it open again."""

import threading
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

# How long a read waits for the file to be open again.
WAIT_SECONDS = 10.0


def _key(key: Any) -> bytes:
    return key.encode() if isinstance(key, str) else bytes(key)


class UnopenedTable:
    """Stands for a KVault table whose file is being opened anew.

    ``rows`` and the deleted keys ``gone`` wait to be written; they can be read, put
    and deleted. Anything else waits for the table, and fails with ``failure`` when it
    did not open.
    """

    # Of the file it has nothing.
    closed = True

    def __init__(self, rows: Mapping[bytes, Any], gone: Iterable[bytes] = ()) -> None:
        self.rows = dict(rows)
        self.gone = set(gone)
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

    def waiting_keys(self) -> list[bytes]:
        return [*self.rows, *self.gone]

    def put(self, key: Any, value: Any) -> None:
        self.gone.discard(_key(key))
        self.rows[_key(key)] = value

    def delete(self, key: Any) -> None:
        self.rows.pop(_key(key), None)
        self.gone.add(_key(key))

    def close(self) -> None:
        """There is nothing to release."""

    def __getitem__(self, key: Any) -> Any:
        found = _key(key)
        if found in self.gone:
            raise KeyError(key)
        return self.rows[found] if found in self.rows else self._there()[key]

    def get(self, key: Any, default: Any = None) -> Any:
        found = _key(key)
        if found in self.gone:
            return default
        if found in self.rows:
            return self.rows[found]
        return self._there().get(key, default)

    def __contains__(self, key: Any) -> bool:
        found = _key(key)
        if found in self.gone:
            return False
        return found in self.rows or key in self._there()

    def __len__(self) -> int:
        return len(self._there())

    def __iter__(self) -> Iterator[Any]:
        return iter(self._there())
