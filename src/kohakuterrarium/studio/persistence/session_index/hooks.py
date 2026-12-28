"""Debounced index snapshots with sidecar writes outside the store worker."""

import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from functools import cache, partial
from pathlib import Path

from kohakuterrarium.session.pearls.record import EVENT_TYPE as PEARL
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.exchange import saved_runs
from kohakuterrarium.studio.persistence.session_index.first_said import (
    first_said_in,
    heard_before,
)
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    REST,
    _has_vector_index,
    _listing_exchange,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _snapshot_entry(store: SessionStore, known: dict | None) -> SessionIndexEntry:
    """Capture store-owned data before passing it to the index writer; ``known`` is the
    row of the session so far."""
    meta = store.load_meta()
    heard = heard_before(known, meta)
    # The preview and the exchange come from the same conversation.
    conversation = cache(partial(said_with, store))
    # What waits says nothing of vectors and need not be committed for this.
    with store.soon(), SessionReadView(store._path) as reader:
        vectors = _has_vector_index(reader, Path(store._path))
    return SessionIndexEntry.from_meta(
        path=Path(store._path),
        meta=meta,
        preview=first_said_in(store, meta, conversation, heard=heard),
        heard=heard,
        has_vector_index=vectors,
        exchange=_listing_exchange(conversation, meta),
        runs=saved_runs(store.state.get, meta),
    )


def push_index_update(
    store: SessionStore, index: SessionIndex
) -> SessionIndexEntry | None:
    """Synchronously snapshot and upsert an externally owned store."""
    try:
        entry = _snapshot_entry(store, index.stored_row(Path(store.path).name))
        index.upsert(entry)
        return entry
    except Exception as exc:  # noqa: BLE001
        logger.warning("push_index_update failed", error=str(exc), exc_info=True)
        return None


class SessionIndexHook:
    """Coalesce event-driven pushes without holding up event persistence.

    A snapshot runs on the store's affinity thread, then the index's shared
    writer persists it. At most one refresh is outstanding per hook. Events that
    are not due yet are written once the time is up, also when none follows; a new version
    of a pearl is due at once. The snapshots of a long conversation come less often, so
    that they take a small part of the store's time.
    Periodic refreshes are asynchronous; ``flush`` forces a current snapshot and waits,
    while ``detach`` stops accepting events and drains outstanding work.
    These lifecycle barriers must be called outside the store worker.
    """

    DEFAULT_FLUSH_EVERY_N_EVENTS = 20
    DEFAULT_FLUSH_EVERY_SECONDS = 5.0

    def __init__(
        self,
        store: SessionStore,
        index: SessionIndex,
        *,
        flush_every_n_events: int | None = None,
        flush_every_seconds: float | None = None,
        push_on_attach: bool = True,
    ) -> None:
        self._store = store
        self._index = index
        self._n = int(
            flush_every_n_events
            if flush_every_n_events is not None
            else self.DEFAULT_FLUSH_EVERY_N_EVENTS
        )
        self._s = float(
            flush_every_seconds
            if flush_every_seconds is not None
            else self.DEFAULT_FLUSH_EVERY_SECONDS
        )
        self._unflushed_events = 0
        self._last_push = time.monotonic()
        # How long the last snapshot kept the processor.
        self._cost = 0.0
        self._attached = False
        self._listener: Callable[[str, dict], None] | None = None
        # Future callbacks may run inline while a refresh is being scheduled.
        self._lock = threading.RLock()
        self._pending: Future | None = None
        self._timer: threading.Timer | None = None
        # Detach before native-table disposal; snapshots use the store worker.
        store._ensure_affinity()
        store._companion_closers.append(self.detach)
        self._attach(push_on_attach=push_on_attach)

    def _attach(self, *, push_on_attach: bool) -> None:
        if self._attached:
            return

        def _on_event(key: str, data: dict) -> None:
            self._on_event(at_once=data.get("type") == PEARL)

        self._listener = _on_event
        self._store.subscribe(_on_event)
        self._attached = True
        if push_on_attach:
            self.flush()

    def _schedule_locked(self) -> Future:
        """Queue one immutable snapshot; the caller owns ``_lock``."""
        self._stop_timer_locked()
        known = self._index.stored_row(Path(self._store.path).name)
        snapshot = self._store.submit(self._snapshot, known)
        self._unflushed_events = 0
        pending = self._pending = Future()
        snapshot.add_done_callback(lambda result: self._push(result, pending))
        return pending

    def _snapshot(self, known: dict | None) -> SessionIndexEntry:
        began = time.thread_time()
        try:
            return _snapshot_entry(self._store, known)
        finally:
            self._cost = time.thread_time() - began

    def _push(self, snapshot: Future, pending: Future) -> None:
        # Called only when the snapshot is ready. Waiting for a store inside
        # the shared writer would block unrelated sessions behind that store.
        try:
            written = self._index.submit_update(snapshot.result())
        except Exception as exc:  # noqa: BLE001
            self._complete_refresh(pending, exc)
            return

        def completed(result: Future) -> None:
            try:
                result.result()
            except Exception as exc:  # noqa: BLE001
                self._complete_refresh(pending, exc)
            else:
                self._complete_refresh(pending)

        written.add_done_callback(completed)

    def _complete_refresh(
        self, pending: Future, error: Exception | None = None
    ) -> None:
        if error is not None:
            logger.warning(
                "index refresh failed",
                error=str(error),
                exc_info=(type(error), error, error.__traceback__),
            )
        # A slow refresh must not make the next event immediately overdue.
        with self._lock:
            self._last_push = time.monotonic()
            if self._attached and self._unflushed_events:
                self._start_timer_locked()
        pending.set_result(None)

    def _start_timer_locked(self) -> None:
        """Write what is left when its time is up; the caller owns ``_lock``."""
        if self._timer is not None:
            return
        waits = max(self._s, REST * self._cost)
        left = max(0.0, self._last_push + waits - time.monotonic())
        self._timer = threading.Timer(left, self._on_time_up)
        self._timer.daemon = True
        self._timer.start()

    def _stop_timer_locked(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _on_time_up(self) -> None:
        with self._lock:
            self._timer = None
            if not self._attached or not self._unflushed_events:
                return
            if self._pending is not None and not self._pending.done():
                return
            try:
                self._schedule_locked()
            except RuntimeError as exc:
                logger.debug("index refresh came after the store", error=str(exc))

    def _on_event(self, *, at_once: bool = False) -> None:
        with self._lock:
            if not self._attached:
                return
            self._unflushed_events += 1
            if self._pending is not None and not self._pending.done():
                return
            since = time.monotonic() - self._last_push
            is_due = self._unflushed_events >= self._n or since >= self._s
            if at_once or (is_due and since >= REST * self._cost):
                self._schedule_locked()
            else:
                self._start_timer_locked()

    def follows(self, store: SessionStore, index: SessionIndex | None = None) -> bool:
        """Whether it keeps the row of ``store`` now, in ``index`` if one is named."""
        is_there = index is None or self._index is index
        return self._attached and self._store is store and is_there

    def changed(self) -> None:
        """Something the row shows changed without an event, as who is in the session."""
        self._on_event()

    def flush(self) -> None:
        """Wait for a snapshot requested after this barrier was entered."""
        with self._lock:
            pending = self._pending
        if pending is not None:
            pending.result()
        with self._lock:
            if not self._attached:
                return
            pending = self._schedule_locked()
        pending.result()

    def detach(self) -> None:
        """Stop listening and drain scheduled work before the store closes."""
        with self._lock:
            if not self._attached or self._listener is None:
                return
            listener = self._listener
            self._attached = False
            self._listener = None
            self._stop_timer_locked()
            pending = self._pending
        try:
            self._store.unsubscribe(listener)
        except Exception as exc:  # noqa: BLE001
            logger.warning("detach unsubscribe failed", error=str(exc), exc_info=True)
        if pending is not None:
            pending.result()

    def __enter__(self) -> "SessionIndexHook":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            self.flush()
        finally:
            self.detach()
