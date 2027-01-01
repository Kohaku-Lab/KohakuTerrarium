"""SessionStore occupancy enrollment around native session-file handles."""

import os
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.session.occupancy.registry import (
    note_leaving,
    note_left,
    register_open_store,
    unregister_open_store,
)
from kohakuterrarium.session.occupancy.gate import ResourceLease, acquire_legacy
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    close_file,
    discard_partial_open,
    release_writer_lock,
)
from kohakuterrarium.session.store.lifecycle.removal import (
    end_failed_start,
    remove_session,
)
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES, open_file
from kohakuterrarium.session.vault.aside import (
    forget_whole,
    keep_whole,
    missing_of_kept,
)
from kohakuterrarium.session.vault.handles import let_go
from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.session.vault.library import Vault
from kohakuterrarium.session.vault.read import open_read_file, read_table_or_absent
from kohakuterrarium.session.vault.states import (
    ABSENT,
    Recent,
    Waiting,
    missing_of_recent,
)
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_LOGS = ("-wal", "-shm")


class OpenedAnew:
    """The file of an open store that is to be opened again.

    Its handles died, as when its drive went away, or another file is at its path.
    """

    def __init__(self, store: "StoreResourceMixin") -> None:
        self._store = store
        self.path = store._path
        # The write-ahead log and its index, as the open file has them.
        self._logs: dict[str, tuple[int, int]] = {}
        # Whether the rows of a former opening are in a safe place.
        self._kept = False

    def found(self) -> tuple[int, int] | None:
        return _which(self.path)

    def keep(self, tables: Mapping[str, Any], waiting: Mapping[str, list]) -> bool:
        self._kept = self.reaches() and keep_whole(self.path, tables, waiting)
        if not self._kept:
            # The log may be the only place that has the last rows.
            self._logs = {}
        return self._kept

    def close(self, vault: Vault) -> None:
        """Close ``vault``, and take its log away: it fits no other file.

        The log of the file that is at the path now stays.
        """
        logs = [f"{self.path}{end}" for end in _LOGS]
        own = [path for path in logs if _which(path) == self._logs.get(path, ABSENT)]
        others = [path for path in logs if path not in own and os.path.exists(path)]
        with _not_deleted(others):
            let_go(vault)
        for path in own:
            with suppress(OSError):
                os.unlink(path)
        self._logs = {}

    def reaches(self) -> bool:
        return self._store._hold.reaches()

    def prepare(self) -> None:
        """Close what else the store has open on the file, and take its locks again."""
        store = self._store
        in_file, store._in_file_closers = store._in_file_closers, []
        for closer in in_file:
            try:
                closer()
            except Exception as error:
                logger.warning("Companion closer failed", error=str(error))
        # A lock of a drive that went away cannot be given back.
        with suppress(OSError):
            store._hold.release()
        store._hold.close()
        store._hold = FileHold(self.path)
        if store._locks_writers:
            note_left(store)
            release_writer_lock(store._writer_lock)
            store._writer_lock = None
            store._writer_lock = acquire_writer_lock(self.path, brief=store._brief)

    def missing(self, recent: Recent) -> dict[str, Waiting]:
        with open_read_file(Path(self.path), snapshot=False) as file:
            there = {name: read_table_or_absent(file, name) for name in TABLE_NAMES}
            if self._kept:
                return missing_of_kept(self.path, there)
            return missing_of_recent(there, recent, self._store._global_event_id)

    def refused(self) -> None:
        store = self._store
        store._hold.release()
        release_writer_lock(store._writer_lock)
        store._writer_lock = None

    def open(self) -> Vault:
        self._store._vault = open_file(self.path)
        # Another file may lie elsewhere behind the same path.
        self._store._owned = None
        self._store.made_file = False
        return self._store._vault

    def opened(self) -> None:
        self._store._hold.take()
        logs = [f"{self.path}{end}" for end in _LOGS]
        self._logs = {path: which for path in logs if (which := _which(path))}

    def written(self) -> None:
        if self._kept:
            self._kept = False
            forget_whole(self.path)


@contextmanager
def _not_deleted(files: list[str]) -> Iterator[None]:
    """Windows: SQLite cannot delete ``files`` inside, though it closes their database.

    Elsewhere it sees by itself that its own file is not at the path.
    """
    with ExitStack() as opened:
        for file in files if os.name == "nt" else ():
            with suppress(OSError):
                opened.enter_context(open(file, "rb"))
        yield


def _which(path: str) -> tuple[int, int] | None:
    """The device and number of the file at ``path``; None when there is none."""
    try:
        found = os.stat(path)
    except (OSError, ValueError):
        return None
    return found.st_dev, found.st_ino


def _is_absent(path: str) -> bool:
    """Whether there is no file at ``path``; not when nobody can tell."""
    try:
        os.stat(path)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False
    return False


class StoreResourceMixin:
    """Enroll legacy occupancy before native open and finish it after disposal."""

    _path: str
    _writer_lock: Any
    _brief: bool
    _resource_lease: ResourceLease | None
    _companion_closers: list[Callable[[], None]]
    _writes: HeldWrites
    _hold: FileHold

    def _enroll_resources(self, *, writer_lock: bool, brief: bool) -> None:
        """Register, enroll, then take the optional writer lock."""
        self._resource_lease = None
        self._writer_lock = None
        # Set once the file is closed.
        self._let_go = threading.Event()
        # Set once the store takes work, or could not be opened.
        self._opening_over = threading.Event()
        # The file with all tables; None until it is open.
        self._vault: Vault | None = None
        self._locks_writers, self._brief = writer_lock, brief
        # Whether this opening makes the file. Only who has the writer lock can say so,
        # and so only one of several openings.
        self.made_file = False
        # Closers of what else is open on the session file itself.
        self._in_file_closers: list[Callable[[], None]] = []
        self._hold = FileHold(self._path)
        try:
            register_open_store(self._path, self)
            self._resource_lease = acquire_legacy(self._path, "open")
            if writer_lock:
                self._writer_lock = acquire_writer_lock(self._path, brief=brief)
                self.made_file = _is_absent(self._path)
        except BaseException:
            unregister_open_store(self._path, self)
            self._opening_over.set()
            self._hold.close()
            self._finish_resource_lease(True)
            raise

    @property
    def holds_writer_lock(self) -> bool:
        """Whether this store is the one that appends to the session."""
        return self._writer_lock is not None

    @property
    def wants_writer_lock(self) -> bool:
        """Whether this store was opened to have the writer lock, which it may wait for."""
        return self._locks_writers

    def _discard_failed_open(self) -> None:
        """Drop partial native handles and finish occupancy with proven release."""
        released = False
        self._writes.end()
        self._hold.release()
        try:
            released = discard_partial_open(self._vault, self._path)
        finally:
            self._hold.close()
            unregister_open_store(self._path, self)
            try:
                if self.made_file:
                    end_failed_start(self._path, self._writer_lock)
                else:
                    release_writer_lock(self._writer_lock)
            finally:
                self._writer_lock = None
                self._opening_over.set()
                self._finish_resource_lease(released)

    def _finish_resource_lease(self, source_released: bool) -> None:
        lease = self._resource_lease
        if lease is None:
            return
        self._resource_lease = None
        lease.finish(source_released=bool(source_released))

    def note_leaving(self) -> None:
        """Have whoever wants to write to the file wait until this store has closed it."""
        if self.holds_writer_lock:
            # The folder of a drive that went away has no name to wait by.
            with suppress(OSError):
                note_leaving(self._path, self)

    def wait_opened(self, seconds: float) -> bool:
        """Wait until the opening of this store is over, also by a failure (blocking)."""
        return self._opening_over.wait(seconds)

    def wait_closed(self, seconds: float) -> bool:
        """Wait until a store that is closing has its file whole and closed (blocking)."""
        return self._let_go.wait(seconds)

    def _close_enrolled_resources(self, *, remove: bool = False) -> None:
        """Close companions, the file and the writer lock, then finish occupancy.

        With ``remove`` the closed file is deleted before anybody gets the lock.
        """
        unregister_open_store(self._path, self)
        released = False
        self._writes.end()
        self._hold.release()
        try:
            closers = [*self._companion_closers, *self._in_file_closers]
            kept_lock = None if remove else self._writer_lock
            released = close_file(self._vault, kept_lock, closers)
        finally:
            self._hold.close()
            if remove and released:
                remove_session(self._path, self._writer_lock)
            elif remove:
                release_writer_lock(self._writer_lock)
            self._writer_lock = None
            self._finish_resource_lease(released)
            note_left(self)
            self._let_go.set()
            logger.debug("SessionStore closed", path=self._path)
