"""Rows of a session file kept in memory until they are committed."""

import os
import threading
import time
from collections.abc import Callable, Hashable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Protocol

from kohakuterrarium.session.vault.handles import let_go
from kohakuterrarium.session.vault.held.table import Group, HeldTable
from kohakuterrarium.session.vault.lenient import is_file_damage, is_no_room
from kohakuterrarium.session.vault.states import (
    NotEarlierError,
    Recent,
    Waiting,
    differ,
)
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
# How long after the file was opened anew, or refused, it may be again.
_ANEW_SECONDS = 10.0
# So often in a row another file at the path with the same rows is taken for another. A
# file system that gives one file many numbers is not asked for them any more.
_SAME_ROWS = 2
# What a file refuses to an opening that is in order; the second, unless it was away.
_NOT_NOW = frozenset({FULL, HELD})
_NOT_AT_ALL = frozenset({READ_ONLY, DENIED})
# How the writes of a thread are committed; without one of these each at once.
_SOON = "soon"
_AS_ONE = "as one"


class ReopenedFile(Protocol):
    """The file of the tables, for when the open one is not at its path any more."""

    path: str

    def found(self) -> Hashable | None:
        """Which file is at the path now; None when there is none."""

    def reaches(self) -> bool:
        """Whether what is open still gets an answer from the file."""

    def keep(self, tables: Mapping[str, Any], waiting: Mapping[str, list]) -> bool:
        """Put the rows of the opened ``tables`` in a safe place, without ``waiting``.

        False when they cannot be read. A place that takes nothing is an error.
        """

    def close(self, vault: Any) -> None:
        """Close ``vault``, whose file is not at the path any more."""

    def prepare(self) -> None:
        """Release what else is open on the file and take its locks again."""

    def missing(self, recent: Recent) -> dict[str, Waiting]:
        """What the file at the path lacks of what was kept, or else of ``recent``.

        Raises ``NotEarlierError`` when it did not become what this process has.
        """

    def refused(self) -> None:
        """Give the locks back; the file at the path belongs to somebody else."""

    def open(self) -> Any:
        """The file as a new ``Vault``."""

    def opened(self) -> None:
        """Every table is open again."""

    def written(self) -> None:
        """All rows are in the file."""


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


class _Damaged(Exception):
    """A table takes no rows, because pages of it are damaged."""

    def __init__(self, table: HeldTable, error: Exception) -> None:
        super().__init__(table.name)
        self.table = table
        self.error = error


class HeldWrites:
    """When the rows of one file are committed, and what waits meanwhile.

    A write goes to memory first. It is committed at once, with all that waits, unless
    its thread writes ``soon`` or ``as_one``. One commit takes the rows of all tables.
    When it fails everything stays in memory and is tried again every
    ``RETRY_SECONDS``. The library never commits these rows by itself. A new opening takes
    the place of one that stays dead at a ``file`` that was away and is back, and of one
    whose file is not at the path any more. ``told`` hears of each failed attempt, and of
    None once everything is written. It is called on any thread.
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
        # Which file is open, which is at the path, and which there was refused when.
        self._own: Hashable | None = None
        self._found: Hashable | None = None
        self._refused: tuple[Hashable, float] | None = None
        # How often in a row another file had the same rows; None once that is not asked.
        self._same: int | None = 0
        self.recent = Recent()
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
        if self._file is not None:
            self._own = self._file.found()
        vault.enable_cache(cap_bytes=KEPT_BYTES, flush_threshold=KEPT_BYTES)

    def table(
        self, name: str, *, buffers: bool = False, leads: bool = False
    ) -> HeldTable:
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
            elif self.group is None and self.gate is not None:
                # A commit that came meanwhile has left these rows out.
                self.gate.wait()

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

    def change(
        self, table: HeldTable, keys: list[bytes], act: Callable[[int], int]
    ) -> None:
        """Have ``act`` change the rows ``keys`` in memory, one caller at a time.

        It is told at which of them to begin and returns how far it came: where the
        table has no more room, what waits is committed first.
        """
        group, at, is_full = self.group, 0, False
        while at < len(keys):
            with self._lock:
                rest = keys[at:]
                replaces = group is not None and table.has_ready(rest)
                if not replaces or self.failure is not None:
                    try:
                        end = act(at)
                    except Exception as error:
                        if is_full or self.failure or not is_no_room(error):
                            raise
                        is_full = True
                    else:
                        table.belong(keys[at:end], group)
                        self._changes += 1
                        if replaces:
                            group.replaced = True
                        at, is_full = end, False
                        if at == len(keys):
                            return
            # What is to be replaced goes first, or what takes the room.
            self.commit_or_hold()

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
        self._begin(error)
        self._told(error)

    def _begin(self, error: Exception) -> None:
        with self._lock:
            if self.failure is None:
                logger.warning("Session file cannot be written", error=str(error))
                self.since = time.time()
            self.failure = error
            self._arm()

    def look(self) -> None:
        """Raise when the file is not there, which SQLite finds out only slowly."""
        if self._file is None:
            return
        self._looked = elapsed()
        self.away = None
        self._found = self._file.found()
        if self._found is None:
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
        """What to say when what is open stays dead, also at a file that is there."""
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
                # The file may have been exchanged under the commit.
                self.look()
                if self._is_other():
                    self._write_or_open_anew()
            except Exception as error:
                self.begin(error)
                raise
            self._was_away = self._suspect = False
            self._anew_at = self._refused = None
            if self._file is not None:
                self._file.written()
            if failed:
                logger.info("Session file is written again")
                self._told(None)

    def _write_or_open_anew(self) -> None:
        if self._refused is not None:
            found, at = self._refused
            if found == self._found and elapsed() - at < _ANEW_SECONDS:
                raise file_gone(self._file.path)
        if self.vault is not None and self._is_other():
            # Nobody is told when it is over in this attempt.
            self._begin(file_gone(self._file.path))
            self._keep_rows()
            self._open_anew(None)
            self._write()
            return
        if self.vault is not None:
            if (problem := self._cut_off()) is None:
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
        self._open_anew(self._stand_aside())
        self._write()

    def _is_other(self) -> bool:
        """Whether another file is at the path than the one that was opened."""
        return self._same is not None and self._found != self._own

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

    def _keep_rows(self) -> None:
        """Have the rows of the opening kept, whose file is not at the path any more."""
        opened = {table.name: table.raw for table in self._tables}
        vault = self._stand_aside()
        waiting = {table.name: table.raw.waiting_keys() for table in self._tables}
        try:
            self._file.keep(opened, waiting)
        except BaseException:
            with self._lock:
                self.vault = vault
                for table in self._tables:
                    table.open_again(opened[table.name])
            raise
        self._file.close(vault)

    def _open_anew(self, old: Any) -> None:
        """Open the file again after ``old``, whose tables stand aside.

        What waits stays in memory, also when that fails.
        """
        vault = None
        try:
            let_go(old)
            self._file.prepare()
            # Opening a file that is gone would make an empty one.
            self.look()
            missing = self._missing()
            vault = self._file.open()
            self._own = self._found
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
                table.open_again(raw, missing[table.name])
        self._file.opened()
        logger.info("Session file opened again", path=self._file.path)

    def _missing(self) -> dict[str, Waiting]:
        """What the file at the path lacks of what was committed, by table."""
        nothing = {table.name: Waiting({}, []) for table in self._tables}
        try:
            missing = nothing | self._file.missing(self.recent)
        except NotEarlierError as error:
            logger.warning(
                "The file at the path did not become this session",
                path=self._file.path,
                error=str(error),
            )
            if not self._is_other():
                # Somebody else writes to it as well.
                return nothing
            self._file.refused()
            self._refused = self._found, elapsed()
            for table in self._tables:
                table.wait_for(self.recent.of(table.name))
            raise file_gone(self._file.path) from error
        if self._is_other() and not self._was_away:
            differs = any(one.rows or one.gone for one in missing.values())
            self._same = 0 if differs else self._same + 1
            if self._same >= _SAME_ROWS:
                self._same = None
        return missing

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
            self._check_groups()
            if not any([table.ready() for table in self._tables]):
                return
        tables, problem = list(self._tables), None
        while tables:
            try:
                self._write_batch(tables)
                break
            except _Damaged as damaged:
                # SQLite has given up the whole transaction; the others make a new one.
                problem = problem or damaged.error
                at = tables.index(damaged.table)
                tables = tables[:at] + ([] if damaged.table.leads else tables[at + 1 :])
        if problem is not None:
            raise problem

    def _check_groups(self) -> None:
        """Raise while an open group has replaced a row that the file refused."""
        if self.failure is not None and any(map(HeldTable.waits, self._tables)):
            raise self.failure.with_traceback(None)

    def _write_batch(self, tables: list[HeldTable]) -> None:
        written = {}
        # Nothing may take the place of a row between here and there.
        with self.vault.batch(), self._lock:
            self._check_groups()
            for table in tables:
                try:
                    written[table.name] = table.write()
                except Exception as error:
                    if is_file_damage(error):
                        raise _Damaged(table, error) from error
                    raise
        if self._file is not None:
            self.recent.add(elapsed(), written)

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

    def keep_gone(self) -> bool:
        """Have the whole session kept when its file is not there but still readable.

        For after :meth:`left`; the file is closed then.
        """
        if self.vault is None or self._file is None or self._file.found() is not None:
            return False
        try:
            if not self._file.keep(self.opened_tables(), {}):
                return False
        except Exception as error:
            logger.warning("Session not kept as a whole", error=str(error))
            return False
        self._file.close(self._stand_aside())
        return True

    def opened_tables(self) -> dict[str, Any]:
        """The tables of the open file by name."""
        return {table.name: table.raw for table in self._tables}

    def let_go(self) -> None:
        """Release the file without another attempt to write what waits."""
        let_go(self._stand_aside())

    def goes_with(self, waiting: Mapping[str, Waiting]) -> bool:
        """Whether no other event took the place of one that waited."""
        for table in self._tables:
            if table.buffers and table.name in waiting:
                rows = waiting[table.name].rows
                there = table.get_many(list(rows))
                if any(map(differ, there, rows.values())):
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
