"""What the occupancy gate knows of a store: enrolled while open, free once released.

A session file is given to a reader that shares nothing with it only when it is
proven that no native handle of a store is left.
"""

import threading

import pytest

import kohakuterrarium.session.search.index as memory_module
import kohakuterrarium.session.store.lifecycle.handle as handle_module
import kohakuterrarium.session.store.lifecycle.resources as resources_module
import kohakuterrarium.session.store.lifecycle.tables as tables_module
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.occupancy.gate import (
    GATE,
    REASON_LEGACY_ENROLLED,
    REASON_LEGACY_PENDING,
    REASON_LEGACY_RELEASE_UNCERTAIN,
    REASON_OK,
    try_fast,
)
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.lock import discard_partial_open
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.vault.handles import dispose, is_disposed
from tests.helpers.waiting import wait_until


@pytest.fixture
def path(tmp_path):
    return tmp_path / "s.kohakutr"


def _reason(path):
    """What someone is told who wants the file for themselves alone."""
    answer = try_fast(path, eligible=True)
    if answer.lease is not None:
        answer.lease.finish(source_released=True)
    return answer.reason


def _table_opens(monkeypatch, before):
    """Call ``before(table)`` each time a store is about to open a table."""

    class Watched(tables_module.KVault):
        def __init__(self, *args, **kwargs):
            before(kwargs["table"])
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(tables_module, "KVault", Watched)


# ── opening ───────────────────────────────────────────────────────


def test_a_file_is_enrolled_until_its_last_store_closes(path):
    first = SessionStore(path)
    assert _reason(path) == REASON_LEGACY_ENROLLED
    second = SessionStore(path)
    assert GATE.snapshot(path).legacy_active == 2
    first.close()
    assert GATE.snapshot(path).legacy_active == 1
    second.close()
    assert not GATE.snapshot(path).registered
    assert _reason(path) == REASON_OK


def test_a_store_is_known_before_it_touches_the_file(path, monkeypatch):
    seen = []

    def look(_table):
        known = live_store_for(path) is not None
        seen.append((GATE.snapshot(path).legacy_active, known))

    real_lock = resources_module.acquire_writer_lock

    def lock(target):
        look(target)
        return real_lock(target)

    monkeypatch.setattr(resources_module, "acquire_writer_lock", lock)
    _table_opens(monkeypatch, look)
    SessionStore(path, writer_lock=True).close()
    assert seen == [(1, True)] * (1 + len(TABLE_NAMES))


def test_a_refused_writer_leaves_no_doubt_about_the_file(path):
    holder = SessionStore(path, writer_lock=True)
    with pytest.raises(SessionLockedError, match="open in this process"):
        SessionStore(path, writer_lock=True)
    assert GATE.snapshot(path).legacy_active == 1
    assert _reason(path) == REASON_LEGACY_ENROLLED
    holder.close()
    assert _reason(path) == REASON_OK


async def test_an_open_waits_for_who_has_the_file_alone(path):
    alone = try_fast(path, eligible=True).lease
    stores = []
    worker = threading.Thread(target=lambda: stores.append(SessionStore(path)))
    worker.start()
    try:
        await wait_until(lambda: GATE.snapshot(path).legacy_pending == 1, timeout=5)
        assert _reason(path) == REASON_LEGACY_PENDING
        assert not path.exists()
    finally:
        alone.finish(source_released=True)
        worker.join(5)
    assert _reason(path) == REASON_LEGACY_ENROLLED
    stores[0].close()


@pytest.mark.parametrize(
    ("table", "error", "cleanup_error"),
    [
        (TABLE_NAMES[0], RuntimeError, None),
        (TABLE_NAMES[-1], RuntimeError, None),
        (TABLE_NAMES[-1], KeyboardInterrupt, None),
        (TABLE_NAMES[-1], RuntimeError, KeyboardInterrupt),
    ],
    ids=["first-table", "last-table", "interrupted", "interrupted-in-cleanup"],
)
def test_after_an_open_that_failed_halfway_the_file_stays_in_doubt(
    path, monkeypatch, table, error, cleanup_error
):
    """The table that failed may still have the file open."""

    def fail(name):
        if name == table:
            raise error("no table")

    def interrupted(*args):
        discard_partial_open(*args)
        raise cleanup_error("stopped")

    with monkeypatch.context() as failing:
        _table_opens(failing, fail)
        if cleanup_error is not None:
            failing.setattr(resources_module, "discard_partial_open", interrupted)
        with pytest.raises(cleanup_error or error):
            SessionStore(path, writer_lock=True)
    assert live_store_for(path) is None
    assert GATE.snapshot(path).legacy_active == 0
    assert _reason(path) == REASON_LEGACY_RELEASE_UNCERTAIN
    # It can still be opened, which settles nothing.
    retry = SessionStore(path, writer_lock=True)
    assert GATE.snapshot(path).legacy_active == 1
    retry.close()
    assert _reason(path) == REASON_LEGACY_RELEASE_UNCERTAIN


def test_an_open_that_fails_with_every_table_there_releases_them(path, monkeypatch):
    SessionStore(path).close()

    def broken_restore(self):
        raise RuntimeError("restore failed")

    monkeypatch.setattr(SessionStore, "_restore_counters", broken_restore)
    with pytest.raises(RuntimeError, match="restore failed"):
        SessionStore.open_readonly(path)
    assert _reason(path) == REASON_OK


# ── closing ───────────────────────────────────────────────────────


@pytest.fixture
def stuck_worker():
    """Give a table a flush worker that does not end in time."""
    release = threading.Event()
    worker = threading.Thread(target=release.wait, args=(30,), daemon=True)
    # A close gives up on it at once rather than after seconds.
    worker.join = lambda timeout=None: None
    worker.start()

    def stuck_worker(table):
        table._daemon_thread = worker

    yield stuck_worker
    release.set()
    threading.Thread.join(worker, 5)


def test_a_file_whose_flush_worker_lives_on_is_in_doubt(path, stuck_worker):
    store = SessionStore(path)
    stuck_worker(store.events.raw.raw)
    store.close()
    assert _reason(path) == REASON_LEGACY_RELEASE_UNCERTAIN


def test_a_failed_companion_leaves_the_file_in_doubt(path):
    store = SessionStore(path)

    def boom():
        raise RuntimeError("closer boom")

    store.register_companion_closer(boom)
    store.close()
    store.close()
    assert is_disposed(store.meta)
    assert _reason(path) == REASON_LEGACY_RELEASE_UNCERTAIN


def _fail_to_close(table, error):
    close = table.close

    def fail():
        close()
        raise error

    table.close = fail


def test_a_table_that_fails_to_close_keeps_no_other_open(path):
    store = SessionStore(path)
    _fail_to_close(store.events.raw.raw, RuntimeError("table close failed"))
    with pytest.raises(RuntimeError, match="table close failed"):
        store.close()
    assert all(is_disposed(getattr(store, name)) for name in TABLE_NAMES)
    assert _reason(path) == REASON_LEGACY_RELEASE_UNCERTAIN


class _Interrupted(BaseException):
    """Unlike an ordinary failure it is not logged and passed over."""


def test_the_first_error_of_a_close_is_the_one_told(path, monkeypatch):
    store = SessionStore(path)
    primary, secondary = _Interrupted("saving"), RuntimeError("closing")

    def persist(*args):
        raise primary

    monkeypatch.setattr(handle_module, "persist_event_counter", persist)
    _fail_to_close(store.events.raw.raw, secondary)
    with pytest.raises(_Interrupted) as caught:
        store.close(update_status=False)
    assert caught.value is primary
    assert caught.value.__cause__ is secondary


def test_an_interrupt_while_the_status_is_written_still_closes(path, monkeypatch):
    store = SessionStore(path)

    def interrupted(status):
        raise KeyboardInterrupt("stopped")

    monkeypatch.setattr(store, "update_status", interrupted)
    with pytest.raises(KeyboardInterrupt):
        store.close()
    assert is_disposed(store.meta)
    assert _reason(path) == REASON_OK


def test_an_interrupt_while_work_runs_leaves_the_tables_to_it(path, monkeypatch):
    store = SessionStore(path)
    started, release = threading.Event(), threading.Event()

    def work():
        started.set()
        assert release.wait(5)
        store.state["done"] = "yes"
        return store.state["done"]

    running = store.submit(work)
    assert started.wait(5)

    def interrupted():
        raise KeyboardInterrupt("stopped")

    try:
        with monkeypatch.context() as stopping:
            stopping.setattr(store, "_shutdown_affinity", interrupted)
            with pytest.raises(KeyboardInterrupt):
                store.close()
        assert _reason(path) == REASON_LEGACY_RELEASE_UNCERTAIN
        with pytest.raises(RuntimeError, match="closed"):
            store.submit(work)
    finally:
        release.set()
    try:
        assert running.result(5) == "yes"
    finally:
        store._shutdown_affinity()
        store._close_enrolled_resources()


class _Table:
    """A table stand-in that records ``close`` and can fail it."""

    def __init__(self, fail=False):
        self.closed = False
        self.fail = fail

    def close(self):
        if self.fail:
            raise RuntimeError("close failed")
        self.closed = True


@pytest.mark.parametrize(
    ("first", "released"),
    [(_Table(), True), (_Table(fail=True), False), (None, False)],
    ids=["closed", "failed", "never-opened"],
)
def test_a_half_open_file_is_released_only_when_every_table_is(first, released):
    last = _Table()
    assert discard_partial_open([("meta", first), ("last", last)], "s") is released
    assert last.closed


def test_a_table_of_the_search_that_was_lost_leaves_the_file_in_doubt(path):
    memory = HistoryIndex(str(path))
    opened = []

    class RejectAppend(list):
        def append(self, value):
            opened.append(value)
            raise MemoryError("track failed")

    memory._resources._handles = RejectAppend(memory._resources._handles)
    try:
        with pytest.raises(MemoryError):
            memory._resources.open(memory_module.TextVault, str(path), table="extra")
        memory.close()
        assert _reason(path) == REASON_LEGACY_RELEASE_UNCERTAIN
    finally:
        memory.close()
        for table in opened:
            dispose(table)
