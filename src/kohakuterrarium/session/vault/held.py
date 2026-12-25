"""Rows of a session file kept in memory until they are committed."""

import os
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import islice
from typing import Any, Protocol

from kohakuterrarium.session.vault.handles import let_go
from kohakuterrarium.session.vault.lenient import is_busy
from kohakuterrarium.session.vault.unopened import UnopenedTable
from kohakuterrarium.utils.file.computer import (
    DENIED,
    FULL,
    HELD,
    READ_ONLY,
    computer_refusal,
    file_gone,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import elapsed

logger = get_logger(__name__)

# How long after a failed attempt the next one begins.
RETRY_SECONDS = 1.0
# Bytes of rows one table keeps in memory.
KEPT_BYTES = 256 << 20
# Writes that wait look this seldom whether the file is still there.
_LOOK_SECONDS = 1.0
# How long after the tables were opened anew they may be again.
_ANEW_SECONDS = 10.0
_ABSENT = object()
# What a file refuses to tables that are in order; the second, unless it was away.
_NOT_NOW = frozenset({FULL, HELD})
_NOT_AT_ALL = frozenset({READ_ONLY, DENIED})
# What a table keeps itself; every other attribute is that of the KVault table.
_OWN = frozenset(
    {"raw", "name", "dirty", "leads", "_writes", "_buffers", "_groups", "_gone"}
    | {"_waiting", "_rows"}
)
# How the writes of a thread are committed; without one of these each at once.
_SOON = "soon"
_AS_ONE = "as one"


@dataclass(frozen=True, slots=True)
class Waiting:
    """What is in memory only of one table: its rows, and the keys deleted there."""

    rows: dict[bytes, Any]
    gone: list[bytes]


class ReopenedFile(Protocol):
    """The file of the tables, for when a drive that went away has come back."""

    path: str

    def is_there(self) -> bool: ...

    def reaches(self) -> bool:
        """Whether what is open still gets an answer from the file."""

    def prepare(self) -> None:
        """Release what else is open on the file and take its locks again."""

    def open_table(self, name: str) -> Any: ...

    def opened(self) -> None:
        """Every table is open again."""


class Gate(Protocol):
    """What decides when rows that may wait are committed."""

    # Whether it commits by itself after a time.
    timed: bool

    def wait(self) -> None:
        """Commit what is in memory with what follows, or once its time is over."""

    def commit_or_hold(self) -> None:
        """Commit what is in memory now, or leave it when the file refuses."""


def _is_free(path: str) -> bool:
    """Windows: whether the file can be written now. SQLite opens one that a program
    holds at that moment for reading only, and keeps it so."""
    if os.name != "nt":
        return False
    try:
        open(path, "r+b").close()
    except OSError:
        return False
    return True


class HeldWrites:
    """When the rows of one file's tables are committed, and what waits meanwhile.

    A write goes to memory first. It is committed at once, with all that waits, unless
    its thread writes ``soon`` or ``as_one``. Tables are written in the order they were
    added. When a write fails everything stays in memory and is tried again every
    ``RETRY_SECONDS``; tables that stay dead at a ``file`` that was away and is back are
    opened anew. ``told`` hears of each failed attempt, and of None once everything is
    written. It is called on any thread.
    """

    def __init__(
        self,
        told: Callable[[Exception | None], None] = lambda error: None,
        *,
        file: ReopenedFile | None = None,
        timer_factory: Callable[..., threading.Timer] = threading.Timer,
    ) -> None:
        self._told = told
        self._file = file
        # Held by the one attempt to write that is made at a time.
        self._attempt = threading.RLock()
        self._looked = 0.0
        # Why the file cannot be read either; None while it is there.
        self.away: Exception | None = None
        # Whether it was away, or failed, since the last write, and when it was opened
        # anew last.
        self._was_away = self._suspect = False
        self._anew_at: float | None = None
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
        self, raw: Any, name: str = "", *, buffers: bool = False, leads: bool = False
    ) -> "HeldTable":
        """``raw`` as a table of this file.

        One that ``buffers`` never commits by itself. The tables after one that
        ``leads`` are not written while it cannot be.
        """
        table = HeldTable(raw, self, name, buffers=buffers, leads=leads or buffers)
        self._tables.append(table)
        return table

    @contextmanager
    def _committing(self, how: str | None) -> Iterator[None]:
        before = getattr(self._scope, "how", None)
        if before is None and how is not None:
            self.look_first()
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

    def quiet(self) -> threading.RLock:
        """Held while rows in memory change, except those of a table that buffers."""
        return self._lock

    def keep(self, act: Callable[[], None]) -> None:
        """Run ``act`` on rows in memory, one caller at a time."""
        with self._lock:
            act()

    def look(self) -> None:
        """Raise when the file is not there, which SQLite finds out only slowly."""
        if self._file is None:
            return
        self._looked = elapsed()
        self.away = None
        if not self._file.is_there():
            self._was_away = self._suspect = True
            self.away = file_gone(self._file.path)
            raise self.away

    def look_first(self) -> None:
        """Keep rows from now on when the file went away since somebody looked last."""
        if self.failure is not None:
            return
        problem = self._cut_off()
        if problem is not None or elapsed() - self._looked >= _LOOK_SECONDS:
            try:
                self.look()
                if problem is not None:
                    # Until the next attempt has opened it anew.
                    self.away = problem
                    raise problem
            except Exception as error:
                self.begin(error)

    def _cut_off(self) -> Exception | None:
        """What to say when the file is there, but the open tables stay dead."""
        if self._file is None or self._file.reaches():
            return None
        return file_gone(self._file.path)

    def commit(self) -> None:
        """Write everything that waits; a failure propagates."""
        with self._attempt:
            failed = self.failure is not None
            try:
                self.look()
                self._write_or_open_anew()
            except Exception as error:
                self.begin(error)
                raise
            self._was_away = self._suspect = False
            self._anew_at = None
            if failed:
                logger.info("Session file is written again")
                self._told(None)

    def _write_or_open_anew(self) -> None:
        if (problem := self._cut_off()) is not None:
            self._anew_at = elapsed()
        else:
            try:
                self._write()
                return
            except Exception as error:
                if not self._is_dead(error):
                    raise
                # Its frames would hold the connection that is to be let go.
                problem = error.with_traceback(None)
            problem.__context__ = problem.__cause__ = None
        self.begin(problem)
        self._open_anew()
        self._write()

    def _is_dead(self, error: Exception) -> bool:
        """Whether ``error`` says that the open tables do not reach the file any more."""
        if self._file is None:
            return False
        refusal = computer_refusal(error, self._file.path)
        code = refusal.code if refusal is not None else ""
        refused = code in _NOT_AT_ALL and not self._was_away
        if code in _NOT_NOW or (refused and not _is_free(self._file.path)):
            return False
        again, self._suspect = self._suspect or refused, True
        if self._anew_at is not None and elapsed() - self._anew_at < _ANEW_SECONDS:
            return False
        if again:
            self._anew_at = elapsed()
        return again

    def _open_anew(self) -> None:
        """Open every table again; what waits stays in memory, also when that fails."""
        with self._lock:
            old = [table.stand_aside() for table in self._tables]
        opened: list[Any] = []
        try:
            self._file.prepare()
            while old:
                let_go(old.pop())
            for table in self._tables:
                opened.append(self._file.open_table(table.name))
        except Exception as error:
            while opened:
                let_go(opened.pop())
            for table in self._tables:
                table.raw.failed(error)
            raise
        with self._lock:
            for table, raw in zip(self._tables, opened, strict=True):
                table.open_again(raw)
        self._file.opened()
        logger.info("Session file opened again", path=self._file.path)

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
        with self._attempt:
            # Whoever makes the last attempt has the tables until it is over.
            pass

    def left(self) -> dict[str, Waiting]:
        """What still waits of each table, once no further attempts are made."""
        self.close()
        if self.failure is None:
            return {}
        waiting = {table.name: table.left() for table in self._tables}
        return {name: one for name, one in waiting.items() if one.rows or one.gone}

    def let_go(self) -> None:
        """Release the tables without another attempt to write what waits."""
        for table in self._tables:
            let_go(table.stand_aside())

    def goes_with(self, waiting: Mapping[str, Waiting]) -> bool:
        """Whether no other event took the place of one that waited."""
        for table in self._tables:
            if table.buffers and table.name in waiting:
                rows = waiting[table.name].rows
                there = table.get_many(list(rows))
                if any(map(_differ, there, rows.values())):
                    return False
        return True

    def put_back(self, waiting: Mapping[str, Waiting]) -> None:
        """Write what :meth:`left` gave; a failure propagates and leaves it waiting."""
        with self._committing(_AS_ONE):
            for table in self._tables:
                if (one := waiting.get(table.name)) is not None:
                    table.put_back(one)
        self.commit()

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
        if not self._attempt.acquire(blocking=False):
            with self._lock:
                self._arm()
            return
        try:
            if not self._closed:
                self.commit()
        except Exception as error:
            logger.debug("Session file still cannot be written", error=str(error))
        finally:
            self._attempt.release()


def _differ(there: Any, waited: Any) -> bool:
    """Whether both are events, and not the same one."""
    if not isinstance(there, dict) or not isinstance(waited, dict):
        return False
    return any(there.get(key) != waited.get(key) for key in ("event_id", "type"))


def _key(key: Any) -> bytes:
    return key.encode() if isinstance(key, str) else bytes(key)


class HeldTable:
    """A KVault table whose writes wait in memory until ``HeldWrites`` commits them.

    Reads through this table see what waits. Rows written together are committed
    together.
    """

    def __init__(
        self, raw: Any, writes: HeldWrites, name: str, *, buffers: bool, leads: bool
    ) -> None:
        self.raw = raw
        self.name = name
        self.leads = leads
        # Whether rows wait here; a table that buffers says so only after a failure.
        self.dirty = False
        self._writes = writes
        self._buffers = buffers
        # How many groups of rows were put into memory.
        self._groups = 0
        # Keys deleted in memory only.
        self._gone: set[bytes] = set()
        # Keys whose rows are in memory only.
        self._waiting: set[bytes] = set()
        self._rows = threading.Lock()
        raw.enable_cache(cap_bytes=KEPT_BYTES, flush_threshold=KEPT_BYTES)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    @property
    def buffers(self) -> bool:
        return self._buffers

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
        if self._buffers:
            with self._rows:
                if self._writes.failure is None:
                    self.raw.put(key, value)
                    self._waiting.add(_key(key))
                    return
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
        with self._rows, self.raw.lock_cache():
            for key, value in items:
                self.raw.put(key, value)
                self._gone.discard(_key(key))
                self._waiting.add(_key(key))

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
            waiting, groups = self._begin_flush()
            try:
                # The vault commits nothing while another thread puts a group together.
                if self.raw.flush_cache() or groups == self._groups:
                    return
            except BaseException:
                self._still_wait(waiting)
                raise
            self._still_wait(waiting)

    def _begin_flush(self) -> tuple[set[bytes], int]:
        with self._writes.quiet(), self._rows:
            self.dirty = False
            waiting, self._waiting = self._waiting, set()
            return waiting, self._groups

    def _still_wait(self, waiting: set[bytes]) -> None:
        with self._rows:
            self._waiting |= waiting

    def stand_aside(self) -> Any:
        """Give the table away to be closed; the rows that wait stay readable here."""
        with self._rows:
            old = self.raw
            if isinstance(old, UnopenedTable):
                rows = old.rows
            else:
                rows = dict(self._read_waiting())
            self.raw = UnopenedTable(rows)
        return old

    def _read_waiting(self) -> Iterator[tuple[bytes, Any]]:
        for key in self._waiting:
            try:
                yield key, self.raw[key]
            except Exception as error:
                # One that was put while the last flush went on is in the file.
                logger.warning("Row not in memory", table=self.name, error=str(error))

    def left(self) -> Waiting:
        """What is in memory only; the file is not asked."""
        aside = isinstance(self.raw, UnopenedTable)
        rows = self.raw.rows if aside else dict(self._read_waiting())
        kept = {key: value for key, value in rows.items() if key not in self._gone}
        return Waiting(kept, list(self._gone))

    def put_back(self, waiting: Waiting) -> None:
        """Take what another handle of the file had in memory only."""
        if self._buffers:
            for key, value in waiting.rows.items():
                self.put(key, value)
        elif waiting.rows:
            self.put_many(list(waiting.rows.items()))
        for key in waiting.gone:
            self.delete(key)

    def open_again(self, raw: Any) -> None:
        """Go on with ``raw``, a newly opened table, and what waits."""
        aside = self.raw
        raw.enable_cache(cap_bytes=KEPT_BYTES, flush_threshold=KEPT_BYTES)
        for key, value in aside.rows.items():
            raw.put(key, value)
        self._waiting = set(aside.rows)
        self.dirty = self.dirty or bool(self._waiting or self._gone)
        self.raw = raw
        aside.opened(raw)

    def flush_cache(self) -> int:
        """Commit what waits in all tables; while the file refuses it goes on waiting."""
        if not self._writes.holding:
            self._writes.commit_or_hold()
        return 0

    # Reading

    def _reach(self, key: Any = None) -> None:
        """Raise when a row, or all of them, would have to come from a file that is away."""
        self._writes.look_first()
        if self._writes.away is not None:
            if key is None or _key(key) not in self._waiting:
                raise self._writes.away.with_traceback(None)

    def __contains__(self, key: Any) -> bool:
        self._reach(key)
        return key in self.raw and not (self._gone and _key(key) in self._gone)

    def __len__(self) -> int:
        self._reach()
        if not self._gone:
            return len(self.raw)
        return sum(1 for _ in self.keys())

    def __iter__(self) -> Iterator[Any]:
        return self.keys()

    def __getitem__(self, key: Any) -> Any:
        if self._gone and _key(key) in self._gone:
            raise KeyError(key)
        self._reach(key)
        return self.raw[key]

    def get(self, key: Any, default: Any = None) -> Any:
        if self._gone and _key(key) in self._gone:
            return default
        self._reach(key)
        return self.raw.get(key, default)

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        if self._writes.away is not None:
            for key in keys:
                self._reach(key)
        values = self.raw.get_many(keys, default)
        if not self._gone:
            return values
        return [
            default if _key(key) in self._gone else value
            for key, value in zip(keys, values)
        ]

    def keys(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        self._reach()
        if not self._gone:
            return self.raw.keys(*args, **kwargs)
        limit = kwargs.pop("limit", None)
        rows = self.raw.keys(*args, **kwargs)
        return islice((key for key in rows if key not in self._gone), limit)

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        self._reach()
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
