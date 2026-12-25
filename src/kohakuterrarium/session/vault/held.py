"""Rows of a session file kept in memory until they are committed."""

import os
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from kohakuterrarium.session.vault.handles import let_go
from kohakuterrarium.session.vault.lenient import is_file_damage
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
# How long after the file was opened anew it may be again.
_ANEW_SECONDS = 10.0
_ABSENT = object()
# What a file refuses to an opening that is in order; the second, unless it was away.
_NOT_NOW = frozenset({FULL, HELD})
_NOT_AT_ALL = frozenset({READ_ONLY, DENIED})
# How the writes of a thread are committed; without one of these each at once.
_SOON = "soon"
_AS_ONE = "as one"


class Group:
    """Rows that belong together; while it is ``open`` more of them follow."""

    __slots__ = ("open",)

    def __init__(self) -> None:
        self.open = True


@dataclass(frozen=True, slots=True)
class Waiting:
    """What is in memory only of one table: its rows, and the keys deleted there."""

    rows: dict[bytes, Any]
    gone: list[bytes]


class ReopenedFile(Protocol):
    """The file of the tables, for when a drive that went away has come back."""

    path: str

    def is_there(self) -> bool: ...

    def prepare(self) -> None:
        """Release what else is open on the file and take its locks again."""

    def open(self) -> Any:
        """The file as a new ``Vault``."""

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
    """When the rows of one file are committed, and what waits meanwhile.

    A write goes to memory first. It is committed at once, with all that waits, unless
    its thread writes ``soon`` or ``as_one``. One commit takes the rows of all tables.
    When it fails everything stays in memory and is tried again every
    ``RETRY_SECONDS``. The library never commits these rows by itself. An opening that stays dead at a ``file`` that was away and is back is replaced by a new one. ``told`` hears of each failed attempt, and of None once
    everything is written. It is called on any thread.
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
        # The opened file; None while it is opened anew.
        self.vault: Any = None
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
        # Held while rows in memory change.
        self._lock = threading.RLock()
        # How many times rows in memory changed.
        self._changes = 0
        self._tables: list[HeldTable] = []
        self._timer: threading.Timer | None = None
        self._closed = False
        self._scope = threading.local()
        self.gate: Gate | None = None
        # Why rows cannot be written; None while they can.
        self.failure: Exception | None = None
        # When the first of these rows began to wait (time.time()).
        self.since: float | None = None

    def open(self, vault: Any) -> None:
        """Take ``vault``, whose rows wait in memory from now on."""
        self.vault = vault
        vault.enable_cache(cap_bytes=KEPT_BYTES, flush_threshold=KEPT_BYTES)

    def table(
        self, name: str, *, buffers: bool = False, leads: bool = False
    ) -> "HeldTable":
        """The table ``name`` of the file.

        One that ``buffers`` never commits by itself. A table that cannot be written
        because its pages are damaged does not keep the others from it, unless it
        ``leads``: then none after it is.
        """
        table = HeldTable(self._raw(self.vault, name), self, name, buffers=buffers)
        table.leads = leads or buffers
        self._tables.append(table)
        return table

    @staticmethod
    def _raw(vault: Any, name: str) -> Any:
        raw = vault.kv(name)
        raw.enable_auto_pack()
        return raw

    @contextmanager
    def _committing(self, how: str | None) -> Iterator[None]:
        before = getattr(self._scope, "how", None)
        if before is None and how is not None:
            self._look_first()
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
        """What this thread writes inside is committed together at the end.

        A commit of another thread leaves it out until then.
        """
        outer = self.holding
        try:
            with self._committing(_SOON if outer else _AS_ONE), self._in_group():
                yield
        finally:
            if not outer:
                self.commit_or_hold()

    @contextmanager
    def _in_group(self) -> Iterator[None]:
        """No commit takes a row that this thread writes inside, until it ends."""
        if self.group is not None:
            yield
            return
        self._scope.group = group = Group()
        try:
            yield
        finally:
            self._scope.group = None
            with self._lock:
                group.open = False
                self._changes += 1

    @property
    def group(self) -> Group | None:
        """What this thread writes now belongs to; None for rows of their own."""
        return getattr(self._scope, "group", None)

    @contextmanager
    def at_once(self) -> Iterator[None]:
        """What this thread writes inside is committed as it is written."""
        outer, self._scope.group = self.group, None
        try:
            with self._committing(None):
                yield
        finally:
            self._scope.group = outer

    @property
    def holding(self) -> bool:
        """Whether what this thread writes now is committed later."""
        how = getattr(self._scope, "how", None)
        return how == _AS_ONE or (
            how == _SOON and self.gate is not None and self.gate.timed
        )

    def change(self, act: Callable[..., Any], *args: Any) -> Any:
        """Run ``act`` on rows in memory, one caller at a time."""
        with self._lock:
            done = act(*args)
            self._changes += 1
            return done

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

    def _look_first(self) -> None:
        """Keep rows from now on when the file went away since somebody looked last."""
        if self.failure is None and elapsed() - self._looked >= _LOOK_SECONDS:
            try:
                self.look()
            except Exception as error:
                self.begin(error)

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
        if self.vault is not None:
            try:
                self._write()
                return
            except Exception as error:
                if not self._is_dead(error):
                    raise
                problem = error
            self.begin(problem)
            # The attempt took seconds, in which the file may have gone away.
            self.look()
        self._open_anew()
        self._write()

    def _is_dead(self, error: Exception) -> bool:
        """Whether ``error`` says that the opening does not reach the file any more."""
        if self._file is None:
            return False
        refusal = computer_refusal(error, self._file.path)
        code = refusal.code if refusal is not None else ""
        refused = code in _NOT_AT_ALL and not self._was_away
        # On Linux a dead opening says that the file is locked.
        in_use = code in _NOT_NOW and not (code == HELD and self._was_away)
        if in_use or (refused and not _is_free(self._file.path)):
            return False
        again, self._suspect = self._suspect or refused, True
        if self._anew_at is not None and elapsed() - self._anew_at < _ANEW_SECONDS:
            return False
        return again

    def _stand_aside(self) -> Any:
        """Give the opening away to be closed; the rows that wait stay readable here."""
        with self._lock:
            vault, self.vault = self.vault, None
            for table in self._tables:
                table.stand_aside()
        return vault

    def _open_anew(self) -> None:
        """Open the file again; what waits stays in memory, also when that fails."""
        old, vault = self._stand_aside(), None
        try:
            let_go(old)
            self._file.prepare()
            # Opening a file that is gone would make an empty one.
            self.look()
            vault = self._file.open()
            vault.enable_cache(cap_bytes=KEPT_BYTES, flush_threshold=KEPT_BYTES)
            opened = [self._raw(vault, table.name) for table in self._tables]
        except Exception as error:
            let_go(vault)
            for table in self._tables:
                table.raw.failed(error)
            raise
        self._anew_at = elapsed()
        with self._lock:
            self.vault = vault
            for table, raw in zip(self._tables, opened, strict=True):
                table.open_again(raw)
        self._file.opened()
        logger.info("Session file opened again", path=self._file.path)

    def _write(self) -> None:
        while True:
            before = self._changes
            self._flush()
            with self._lock:
                if self.failure is None:
                    return
                if before != self._changes:
                    continue
                self.failure = self.since = None
                self._disarm()
                return

    def _flush(self) -> None:
        """One commit for all tables, without the rows of groups that are open.

        A damaged table is left out of it, with what may not be written before its rows,
        and is the error at the end.
        """
        with self._lock:
            if not any(table.ready() for table in self._tables):
                return
        problem: Exception | None = None
        vault = self.vault
        with vault.batch():
            # Nothing may take the place of a row between here and there.
            with self._lock:
                for table in self._tables:
                    try:
                        table.write(vault)
                    except Exception as error:
                        if not is_file_damage(error):
                            raise
                        problem = problem or error
                        if table.leads:
                            break
        if problem is not None:
            raise problem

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
        """Release the file without another attempt to write what waits."""
        let_go(self._stand_aside())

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
        with self._committing(_AS_ONE), self._in_group():
            for table in self._tables:
                if (one := waiting.get(table.name)) is not None:
                    table.put_back(one)
        self.commit()

    def end(self) -> None:
        """Close for good, before the file is released."""
        self.close()
        self.gate = None
        self.failure = None
        for table in self._tables:
            table.release()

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

    Reads through this table see what waits.
    """

    def __init__(
        self, raw: Any, writes: HeldWrites, name: str, *, buffers: bool = False
    ) -> None:
        self.raw = raw
        self.name = name
        # Whether no table after it may be written while it cannot be.
        self.leads = False
        # Whether its rows wait until something else has them committed.
        self.buffers = buffers
        self._writes = writes
        # The open groups that rows in memory belong to.
        self._groups: dict[bytes, Group] = {}
        self._hold()

    def _hold(self) -> None:
        """Have the library keep what waits until ``write``."""
        self._held = self.raw.lock_cache()
        self._held.__enter__()

    def release(self) -> None:
        """Let the library write what waits when the file is closed."""
        held, self._held = self._held, None
        if held is not None:
            held.__exit__(None, None, None)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    # Writing

    def __setitem__(self, key: Any, value: Any) -> None:
        self.put(key, value)

    def put(self, key: Any, value: Any) -> None:
        self._writes.change(self._put, key, value)
        self._wrote()

    def _put(self, key: Any, value: Any) -> None:
        self.raw.put(key, value)
        self._belongs(key)

    def _belongs(self, key: Any) -> None:
        if (group := self._writes.group) is not None:
            self._groups[_key(key)] = group
        else:
            self._groups.pop(_key(key), None)

    def put_many(self, items: list | tuple) -> None:
        self._writes.change(self._put_each, items)
        self._wrote()

    def _put_each(self, items: list | tuple) -> None:
        for key, value in items:
            self._put(key, value)

    def update(self, other: Any = (), **kwargs: Any) -> None:
        self.put_many(list(dict(other, **kwargs).items()))

    def delete(self, key: Any) -> bool:
        found = key in self
        if found:
            self._writes.change(self._delete, key)
            self._wrote()
        return found

    def _delete(self, key: Any) -> None:
        self.raw.delete(key)
        self._belongs(key)

    def ready(self) -> list[bytes]:
        """The keys of what waits, without that of open groups."""
        groups = self._groups
        for key in [key for key, group in groups.items() if not group.open]:
            del groups[key]
        return [key for key in self.raw.waiting_keys() if key not in groups]

    def write(self, vault: Any) -> None:
        """Write what is ready in the open batch of ``vault``: all of it or nothing."""
        if not (keys := self.ready()):
            return
        found = list(zip(keys, self.raw.get_many(keys, _ABSENT), strict=True))
        with vault.batch():
            if rows := [row for row in found if row[1] is not _ABSENT]:
                self.raw.put_many(rows)
            for key, value in found:
                if value is _ABSENT:
                    self.raw.delete(key)

    def __delitem__(self, key: Any) -> None:
        if not self.delete(key):
            raise KeyError(key)

    def _wrote(self) -> None:
        if not self.buffers:
            self._writes.wrote()

    def stand_aside(self) -> None:
        """Let go of the opened table; what waits stays readable and can be added to."""
        waiting = self.left()
        self._held = None
        self.raw = UnopenedTable(waiting.rows, waiting.gone)

    def left(self) -> Waiting:
        """What is in memory only; the file is not asked."""
        rows: dict[bytes, Any] = {}
        gone: list[bytes] = []
        for key in self.raw.waiting_keys():
            try:
                value = self.raw.get(key, _ABSENT)
            except Exception as error:
                # One that was written in this moment is in the file.
                logger.warning("Row not in memory", table=self.name, error=str(error))
                continue
            if value is _ABSENT:
                gone.append(key)
            else:
                rows[key] = value
        return Waiting(rows, gone)

    def put_back(self, waiting: Waiting) -> None:
        """Take what another handle of the file had in memory only."""
        if waiting.rows:
            self.put_many(list(waiting.rows.items()))
        for key in waiting.gone:
            self.delete(key)

    def open_again(self, raw: Any) -> None:
        """Go on with ``raw``, a newly opened table, and what waits."""
        aside = self.raw
        for key, value in aside.rows.items():
            raw.put(key, value)
        for key in aside.gone:
            raw.delete(key)
        self.raw = raw
        self._hold()
        aside.opened(raw)

    def flush_cache(self) -> int:
        """Commit what waits in all tables; while the file refuses it goes on waiting."""
        if not self._writes.holding:
            self._writes.commit_or_hold()
        return 0

    # Reading

    def _reach(self, *keys: Any) -> None:
        """Raise when a row, or all of them, would have to come from a file that is away."""
        if (away := self._writes.away) is None:
            return
        if not keys or not set(map(_key, keys)).issubset(self.raw.waiting_keys()):
            raise away.with_traceback(None)

    def __contains__(self, key: Any) -> bool:
        self._reach(key)
        return key in self.raw

    def __len__(self) -> int:
        self._reach()
        return len(self.raw)

    def __iter__(self) -> Iterator[Any]:
        return self.keys()

    def __getitem__(self, key: Any) -> Any:
        self._reach(key)
        return self.raw[key]

    def get(self, key: Any, default: Any = None) -> Any:
        self._reach(key)
        return self.raw.get(key, default)

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        if keys:
            self._reach(*keys)
        return self.raw.get_many(keys, default)

    def keys(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        self._reach()
        return self.raw.keys(*args, **kwargs)

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        self._reach()
        return self.raw.items(*args, **kwargs)

    def values(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        self._reach()
        return self.raw.values(*args, **kwargs)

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
