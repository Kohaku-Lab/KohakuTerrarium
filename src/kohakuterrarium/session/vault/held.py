"""Rows of a session file kept in memory while the file cannot be written."""

import threading
import time
from collections.abc import Callable, Iterator
from itertools import islice
from typing import Any

from kohakuterrarium.session.vault.lenient import cannot_write, is_busy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long after a failed attempt the next one begins.
RETRY_SECONDS = 1.0
# Bytes of rows one table keeps in memory.
KEPT_BYTES = 256 << 20
_ABSENT = object()
_OWN = frozenset({"raw", "dirty", "_writes", "_buffers", "_cached", "_gone"})


class HeldWrites:
    """Whether the tables of one file are written directly or wait in memory.

    The first write that fails makes every table keep its rows, so that nothing
    else waits for the file. All of them are written, in the order the tables were
    added, as soon as an attempt succeeds; one is made every ``RETRY_SECONDS``.
    ``told`` hears of each failed attempt, and of None once everything is written.
    It is called on any thread.
    """

    def __init__(
        self,
        told: Callable[[Exception | None], None] = lambda error: None,
        *,
        timer_factory: Callable[..., threading.Timer] = threading.Timer,
    ) -> None:
        self._told = told
        self._timer_factory = timer_factory
        self._lock = threading.RLock()
        self._tables: list[HeldTable] = []
        self._timer: threading.Timer | None = None
        self._closed = False
        # Why rows wait in memory; None while they are written directly.
        self.failure: Exception | None = None
        # When the first of these rows began to wait (time.time()).
        self.since: float | None = None

    def table(self, raw: Any, *, buffers: bool = False) -> "HeldTable":
        """``raw`` as a table of this file; one that ``buffers`` always waits for a commit."""
        table = HeldTable(raw, self, buffers=buffers)
        self._tables.append(table)
        return table

    def begin(self, error: Exception) -> None:
        """Keep rows in memory from now on, for ``error``."""
        with self._lock:
            if self.failure is None:
                logger.warning("Session file cannot be written", error=str(error))
                self.since = time.time()
            self.failure = error
            self._arm()
        self._told(error)

    def keep(self, act: Callable[[], None]) -> bool:
        """Run ``act`` on rows in memory; False when the file is written directly."""
        with self._lock:
            if self.failure is None:
                return False
            act()
            return True

    def commit(self) -> None:
        """Write everything that waits; a failure propagates."""
        failed = self.failure is not None
        try:
            self._write()
        except Exception as error:
            self.begin(error)
            raise
        if failed:
            logger.info("Session file is written again")
            self._told(None)

    def _write(self) -> None:
        while True:
            problem: Exception | None = None
            for table in self._tables:
                try:
                    table.write()
                except Exception as error:
                    # What others refer to comes first, and a locked file is so for all.
                    if table.buffers or is_busy(error):
                        raise
                    problem = problem or error
            if problem is not None:
                raise problem
            with self._lock:
                if self.failure is None:
                    return
                if any(table.dirty for table in self._tables):
                    continue
                for table in self._tables:
                    table.direct()
                self.failure = self.since = None
                self._disarm()
                return

    def close(self) -> None:
        """Make no further attempts."""
        with self._lock:
            self._closed = True
            self._disarm()

    def end(self) -> None:
        """Close for good, before the tables are released."""
        self.close()
        # The frames of the error hold the connection of its table.
        self.failure = None

    def _arm(self) -> None:
        if self._closed or self._timer is not None:
            return
        self._timer = self._timer_factory(RETRY_SECONDS, self._retry)
        self._timer.daemon = True
        self._timer.start()

    def _disarm(self) -> None:
        timer, self._timer = self._timer, None
        if timer is not None:
            timer.cancel()

    def _retry(self) -> None:
        with self._lock:
            self._timer = None
            if self._closed or self.failure is None:
                return
        try:
            self.commit()
        except Exception as error:
            logger.debug("Session file still cannot be written", error=str(error))


def _key(key: Any) -> bytes:
    return key.encode() if isinstance(key, str) else bytes(key)


class HeldTable:
    """A KVault table whose writes wait in memory while its file cannot be written.

    Reads through this table see what waits. Rows written together are committed
    together.
    """

    def __init__(self, raw: Any, writes: HeldWrites, *, buffers: bool) -> None:
        self.raw = raw
        self.dirty = False
        self._writes = writes
        self._buffers = buffers
        # Whether puts go to memory.
        self._cached = False
        # Keys deleted in memory only.
        self._gone: set[bytes] = set()
        if buffers:
            self._keep_rows()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in _OWN or hasattr(type(self), name):
            object.__setattr__(self, name, value)
        else:
            setattr(self.raw, name, value)

    @property
    def buffers(self) -> bool:
        """Whether rows always wait for a commit."""
        return self._buffers

    def _keep_rows(self) -> None:
        if not self._cached:
            self.raw.enable_cache(cap_bytes=KEPT_BYTES, flush_threshold=KEPT_BYTES)
            self._cached = True

    # Writing

    def __setitem__(self, key: Any, value: Any) -> None:
        self.put(key, value)

    def put(self, key: Any, value: Any) -> None:
        if isinstance(value, (bytearray, memoryview)):
            value = bytes(value)
        if not self._buffers:
            # A batch waits once for a busy file, a single put of KVault four times.
            self.put_many([(key, value)])
        elif not self._writes.keep(lambda: self._put([(key, value)])):
            self.raw.put(key, value)

    def put_many(self, items: list | tuple) -> None:
        self._apply(lambda: self.raw.put_many(items), lambda: self._put(items))

    def update(self, other: Any = (), **kwargs: Any) -> None:
        self.put_many(list(dict(other, **kwargs).items()))

    def delete(self, key: Any) -> bool:
        found = key in self
        if found:
            self._apply(lambda: self.raw.delete(key), lambda: self._delete(key))
        return found

    def __delitem__(self, key: Any) -> None:
        if not self.delete(key):
            raise KeyError(key)

    def _apply(self, direct: Callable[[], Any], held: Callable[[], None]) -> None:
        while not self._writes.keep(held):
            try:
                direct()
                return
            except Exception as error:
                if not cannot_write(error):
                    raise
                self._writes.begin(error)

    def _put(self, items: list | tuple) -> None:
        self._keep_rows()
        self.dirty = True
        with self.raw.lock_cache():
            for key, value in items:
                self.raw.put(key, value)
                self._gone.discard(_key(key))

    def _delete(self, key: Any) -> None:
        self.dirty = True
        self._gone.add(_key(key))

    def _delete_now(self, key: bytes) -> None:
        # A row written again in the meantime stays.
        if key in self._gone:
            self.raw.delete(key)
            self._gone.discard(key)

    def write(self) -> None:
        """Commit what waits; a failure propagates and leaves it waiting."""
        if not self.dirty and not self._buffers:
            return
        gone = list(self._gone)
        self.dirty = False
        try:
            self.raw.flush_cache()
            for key in gone:
                self._writes.keep(lambda key=key: self._delete_now(key))
        except BaseException:
            self.dirty = True
            raise

    def direct(self) -> None:
        """Write directly again; nothing may wait."""
        if self._cached and not self._buffers:
            self.raw.disable_cache()
            self._cached = False

    def flush_cache(self) -> int:
        """Commit what waits; while the file cannot be written it goes on waiting."""
        if self._writes.failure is not None:
            return 0
        try:
            return self.raw.flush_cache()
        except Exception as error:
            if not cannot_write(error):
                raise
            self._writes.begin(error)
            return 0

    # Reading

    def __contains__(self, key: Any) -> bool:
        return key in self.raw and not (self._gone and _key(key) in self._gone)

    def __len__(self) -> int:
        if not self._gone:
            return len(self.raw)
        return sum(1 for _ in self.keys())

    def __iter__(self) -> Iterator[Any]:
        return self.keys()

    def __getitem__(self, key: Any) -> Any:
        if self._gone and _key(key) in self._gone:
            raise KeyError(key)
        return self.raw[key]

    def get(self, key: Any, default: Any = None) -> Any:
        if self._gone and _key(key) in self._gone:
            return default
        return self.raw.get(key, default)

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        values = self.raw.get_many(keys, default)
        if not self._gone:
            return values
        return [
            default if _key(key) in self._gone else value
            for key, value in zip(keys, values)
        ]

    def keys(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        if not self._gone:
            return self.raw.keys(*args, **kwargs)
        limit = kwargs.pop("limit", None)
        rows = self.raw.keys(*args, **kwargs)
        return islice((key for key in rows if key not in self._gone), limit)

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        if not self._gone:
            return self.raw.items(*args, **kwargs)
        limit = kwargs.pop("limit", None)
        rows = self.raw.items(*args, **kwargs)
        return islice((row for row in rows if row[0] not in self._gone), limit)

    def values(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        for _, value in self.items(*args, **kwargs):
            yield value

    def pop(self, key: Any, *default: Any) -> Any:
        value = self.get(key, _ABSENT)
        if value is _ABSENT:
            if default:
                return default[0]
            raise KeyError(key)
        self.delete(key)
        return value

    def setdefault(self, key: Any, default: Any = None) -> Any:
        value = self.get(key, _ABSENT)
        if value is _ABSENT:
            self[key] = value = default
        return value
