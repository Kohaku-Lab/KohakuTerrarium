"""SessionStore occupancy enrollment around native session-file handles."""

import os
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from kohakuterrarium.session.occupancy.registry import (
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
from kohakuterrarium.session.store.lifecycle.tables import open_file
from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.session.vault.library import Vault
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class OpenedAnew:
    """The file of an open store whose handles died, as when its drive went away."""

    def __init__(self, store: "StoreResourceMixin") -> None:
        self._store = store
        self.path = store._path

    def is_there(self) -> bool:
        return os.path.exists(self.path)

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
            with suppress(OSError):
                release_writer_lock(store._writer_lock)
            store._writer_lock = None
            store._writer_lock = acquire_writer_lock(self.path)

    def open(self) -> Vault:
        self._store._vault = open_file(self.path)
        return self._store._vault

    def opened(self) -> None:
        self._store._hold.take()


class StoreResourceMixin:
    """Enroll legacy occupancy before native open and finish it after disposal."""

    _path: str
    _writer_lock: Any
    _resource_lease: ResourceLease | None
    _companion_closers: list[Callable[[], None]]
    _writes: HeldWrites
    _hold: FileHold

    def _enroll_resources(self, *, writer_lock: bool) -> None:
        """Register, enroll, then take the optional writer lock."""
        self._resource_lease = None
        self._writer_lock = None
        # The file with all tables; None until it is open.
        self._vault: Vault | None = None
        self._locks_writers = writer_lock
        # Closers of what else is open on the session file itself.
        self._in_file_closers: list[Callable[[], None]] = []
        self._hold = FileHold(self._path)
        register_open_store(self._path, self)
        try:
            self._resource_lease = acquire_legacy(self._path, "open")
            if writer_lock:
                self._writer_lock = acquire_writer_lock(self._path)
        except BaseException:
            unregister_open_store(self._path, self)
            self._hold.close()
            self._finish_resource_lease(True)
            raise

    def _discard_failed_open(self) -> None:
        """Drop partial native handles and finish occupancy with proven release."""
        released = False
        self._writes.end()
        self._hold.release()
        try:
            released = discard_partial_open(self._vault, self._path)
        finally:
            self._hold.close()
            try:
                release_writer_lock(self._writer_lock)
            finally:
                self._writer_lock = None
                unregister_open_store(self._path, self)
                self._finish_resource_lease(released)

    def _finish_resource_lease(self, source_released: bool) -> None:
        lease = self._resource_lease
        if lease is None:
            return
        self._resource_lease = None
        lease.finish(source_released=bool(source_released))

    def _close_enrolled_resources(self) -> None:
        """Close companions, the file and the writer lock, then finish occupancy."""
        unregister_open_store(self._path, self)
        released = False
        self._writes.end()
        self._hold.release()
        try:
            closers = [*self._companion_closers, *self._in_file_closers]
            released = close_file(self._vault, self._writer_lock, closers)
        finally:
            self._writer_lock = None
            self._hold.close()
            self._finish_resource_lease(released)
            logger.debug("SessionStore closed", path=self._path)
