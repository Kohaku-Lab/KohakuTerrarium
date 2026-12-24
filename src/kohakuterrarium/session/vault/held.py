"""Rows of a session file kept in memory until they are committed."""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from itertools import islice
from typing import Any, Protocol

from kohakuterrarium.session.vault.lenient import is_busy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long after a failed attempt the next one begins.
RETRY_SECONDS = 1.0
# Bytes of rows one table keeps in memory.
KEPT_BYTES = 256 << 20
_ABSENT = object()
_OWN = frozenset({"raw", "dirty", "leads", "_writes", "_buffers", "_groups", "_gone"})
# How the writes of a thread are committed; without one of these each at once.
_SOON = "soon"
_AS_ONE = "as one"


class Gate(Protocol):
    """What decides when rows that may wait are committed."""

    # Whether it commits by itself after a time.
    timed: bool

    def wait(self) -> None:
        """Commit what is in memory with what follows, or once its time is over."""

    def commit_or_hold(self) -> None:
        """Commit what is in memory now, or leave it when the file refuses."""


class HeldWrites:
    """When the rows of one file's tables are committed, and what waits meanwhile.

    A write goes to memory first. It is committed at once, with all that waits, unless
    its thread writes ``soon`` or ``as_one``. Tables are written in the order they were
    added. When a write fails everything stays in memory and is tried again every
    ``RETRY_SECONDS``: ``told`` hears of each failed attempt, and of None once
    everything is written. It is called on any thread.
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
        self._scope = threading.local()
        self.gate: Gate | None = None
        # Why rows cannot be written; None while they can.
        self.failure: Exception | None = None
        # When the first of these rows began to wait (time.time()).
        self.since: float | None = None

    def table(
        self, raw: Any, *, buffers: bool = False, leads: bool = False
    ) -> "HeldTable":
        """``raw`` as a table of this file.

        One that ``buffers`` never commits by itself. The tables after one that
        ``leads`` are not written while it cannot be.
        """
        table = HeldTable(raw, self, buffers=buffers, leads=leads or buffers)
        self._tables.append(table)
        return table

    @contextmanager
    def _committing(self, how: str | None) -> Iterator[None]:
        before = getattr(self._scope, "how", None)
        self._scope.how = how
        try:
            yield
        finally:
            self._scope.how = before

    @contextmanager
    def soon(self) -> Iterator[None]:
        """What this thread writes inside may wait for the gate's time."""
        with self._committing(getattr(self._scope, "how", None) or _SOON):
            yield

    @contextmanager
    def as_one(self) -> Iterator[None]:
        """What this thread writes inside is committed together at the end."""
        outer = self.holding
        try:
            with self._committing(_SOON if outer else _AS_ONE):
                yield
        finally:
            if not outer:
                self.commit_or_hold()

    @contextmanager
    def at_once(self) -> Iterator[None]:
        """What this thread writes inside is committed as it is written."""
        with self._committing(None):
            yield

    @property
    def holding(self) -> bool:
        """Whether what this thread writes now is committed later."""
        how = getattr(self._scope, "how", None)
        return how == _AS_ONE or (
            how == _SOON and self.gate is not None and self.gate.timed
        )

    def wrote(self) -> None:
        """Have the rows just put into memory committed, now or later."""
        if self.failure is not None:
            return
        if not self.holding:
            self.commit_or_hold()
        elif self.gate is not None:
            self.gate.wait()

    def commit_or_hold(self) -> None:
        """Commit what is in memory now, or leave it there when the file refuses."""
        if self.gate is not None:
            self.gate.commit_or_hold()
        elif self.failure is None:
            try:
                self.commit()
            except Exception as error:
                logger.debug("Session rows wait", error=str(error))

    def begin(self, error: Exception) -> None:
        """Keep rows in memory from now on, for ``error``."""
        with self._lock:
            if self.failure is None:
                logger.warning("Session file cannot be written", error=str(error))
                self.since = time.time()
            self.failure = error
            self._arm()
        self._told(error)

    def keep(self, act: Callable[[], None]) -> None:
        """Run ``act`` on rows in memory, one caller at a time."""
        with self._lock:
            act()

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
                    # A locked file is so for all.
                    if table.leads or is_busy(error):
                        raise
                    problem = problem or error
            if problem is not None:
                raise problem
            with self._lock:
                if self.failure is None:
                    return
                if any(table.dirty for table in self._tables):
                    continue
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
        self.gate = None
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
    """A KVault table whose writes wait in memory until ``HeldWrites`` commits them.

    Reads through this table see what waits. Rows written together are committed
    together.
    """

    def __init__(
        self, raw: Any, writes: HeldWrites, *, buffers: bool, leads: bool
    ) -> None:
        self.raw = raw
        self.leads = leads
        # Whether rows wait here; a table that buffers says so only after a failure.
        self.dirty = False
        self._writes = writes
        self._buffers = buffers
        # How many groups of rows were put into memory.
        self._groups = 0
        # Keys deleted in memory only.
        self._gone: set[bytes] = set()
        raw.enable_cache(cap_bytes=KEPT_BYTES, flush_threshold=KEPT_BYTES)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in _OWN or hasattr(type(self), name):
            object.__setattr__(self, name, value)
        else:
            setattr(self.raw, name, value)

    # Writing

    def __setitem__(self, key: Any, value: Any) -> None:
        self.put(key, value)

    def put(self, key: Any, value: Any) -> None:
        if isinstance(value, (bytearray, memoryview)):
            value = bytes(value)
        if self._buffers and self._writes.failure is None:
            self.raw.put(key, value)
        else:
            self.put_many([(key, value)])

    def put_many(self, items: list | tuple) -> None:
        self._change(lambda: self._put(items))

    def update(self, other: Any = (), **kwargs: Any) -> None:
        self.put_many(list(dict(other, **kwargs).items()))

    def delete(self, key: Any) -> bool:
        found = key in self
        if found:
            self._change(lambda: self._delete(key))
        return found

    def __delitem__(self, key: Any) -> None:
        if not self.delete(key):
            raise KeyError(key)

    def _change(self, change: Callable[[], None]) -> None:
        self._writes.keep(change)
        if not self._buffers:
            self._writes.wrote()

    def _put(self, items: list | tuple) -> None:
        self.dirty = True
        self._groups += 1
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
        try:
            self._flush()
            for key in list(self._gone):
                self._writes.keep(lambda key=key: self._delete_now(key))
        except BaseException:
            self.dirty = True
            raise

    def _flush(self) -> None:
        while True:
            self._writes.keep(self._clean)
            groups = self._groups
            # The vault commits nothing while another thread puts a group together.
            if self.raw.flush_cache() or groups == self._groups:
                return

    def _clean(self) -> None:
        self.dirty = False

    def flush_cache(self) -> int:
        """Commit what waits in all tables; while the file refuses it goes on waiting."""
        if not self._writes.holding:
            self._writes.commit_or_hold()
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
