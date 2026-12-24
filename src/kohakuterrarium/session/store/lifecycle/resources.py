"""SessionStore occupancy enrollment around native session-file handles."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.occupancy.registry import (
    close_parked,
    register_open_store,
    unregister_open_store,
)
from kohakuterrarium.session.occupancy.gate import ResourceLease, acquire_legacy
from kohakuterrarium.session.store.lifecycle.lock import (
    TABLE_ATTRS,
    acquire_writer_lock,
    close_tables,
    discard_partial_open,
    release_writer_lock,
)
from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class StoreResourceMixin:
    """Enroll legacy occupancy before native open and finish it after disposal."""

    _path: str
    _writer_lock: Any
    _resource_lease: ResourceLease | None
    _companion_closers: list[Callable[[], None]]
    _writes: HeldWrites
    _hold: FileHold | None

    def _enroll_resources(self, *, writer_lock: bool) -> None:
        """Register, enroll, then take the optional writer lock."""
        self._resource_lease = None
        self._writer_lock = None
        self._hold = None
        register_open_store(self._path, self)
        try:
            self._resource_lease = acquire_legacy(self._path, "open")
            if writer_lock:
                self._writer_lock = acquire_writer_lock(self._path)
        except BaseException:
            unregister_open_store(self._path, self)
            self._finish_resource_lease(True)
            raise

    def _discard_failed_open(self) -> None:
        """Drop partial native handles and finish occupancy with proven release."""
        released = False
        self._writes.close()
        self._release_hold()
        try:
            released = discard_partial_open(
                [(name, getattr(self, name, None)) for name in TABLE_ATTRS], self._path
            )
        finally:
            self._close_hold()
            try:
                release_writer_lock(self._writer_lock)
            finally:
                self._writer_lock = None
                unregister_open_store(self._path, self)
                self._finish_resource_lease(released)

    @property
    def keeps_its_lock(self) -> bool:
        """Whether closing another handle on the file leaves this store its lock."""
        return self._hold is not None and self._hold.held

    def _release_hold(self) -> None:
        if self._hold is not None:
            self._hold.release()

    def _close_hold(self) -> None:
        if self._hold is not None:
            self._hold.close()

    def _finish_resource_lease(self, source_released: bool) -> None:
        lease = self._resource_lease
        if lease is None:
            return
        self._resource_lease = None
        lease.finish(source_released=bool(source_released))

    def _close_enrolled_resources(self) -> None:
        """Close tables, companions, and the writer lock, then finish occupancy."""
        unregister_open_store(self._path, self)
        released = False
        self._writes.close()
        self._release_hold()
        try:
            tables = tuple(getattr(self, name) for name in TABLE_ATTRS)
            released = close_tables(tables, self._writer_lock, self._companion_closers)
        finally:
            self._writer_lock = None
            self._close_hold()
            close_parked(self._path)
            self._finish_resource_lease(released)
            logger.debug("SessionStore closed", path=self._path)
