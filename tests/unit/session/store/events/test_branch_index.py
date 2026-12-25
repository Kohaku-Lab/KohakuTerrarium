"""The largest branch of a turn, while events are written, lost and read at once."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import kohakuterrarium.session.store.events.digest_store as digest_store
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.branch_index import BranchIndex


class Pause:
    """Stops a thread at its first call until it is released."""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self, keys):
        if not self.entered.is_set():
            self.entered.set()
            assert self.release.wait(5)


def _fail(keys):
    raise OSError("disk trouble")


def _fail_once():
    failed = []

    def fail(keys):
        if not failed:
            failed.append(True)
            raise OSError("disk trouble")

    return fail


def _scan_rows(store) -> None:
    """Withhold the digest's maxima so the index rebuilds from the event rows."""
    store.digest_branch_maxima = lambda agent: None


def _add(store, turn, branch, agent="a", kind="text", **data):
    return store.append_event(agent, kind, data, turn_index=turn, branch_id=branch)


def test_maxima_survive_append_mirror_fork_and_reopen(store, open_store, watch):
    _add(store, 1, 2, kind="user_message", content="original")
    _add(store, 1, 9, agent="b", kind="user_message", content="other")
    reads = []
    watch(store).before_read = reads.append
    assert store.max_branch_id("a", 1) == 2
    reads.clear()
    assert [store.max_branch_id("a", turn) for turn in (1, 2, 3)] == [2, 0, 0]
    _, cut = _add(store, 2, 7, kind="user_message", content="mirrored", event_id=500)
    replaced_key, _ = _add(store, 1, 4)
    assert [store.max_branch_id("a", turn) for turn in (1, 2)] == [4, 7]
    assert reads == []
    child = store.fork(store.path.replace("s.koh", "child.koh"), at_event_id=cut)
    child.close()
    child = open_store("child.kohakutr")
    assert [child.max_branch_id("a", turn) for turn in (1, 2)] == [2, 7]
    assert child.max_branch_id("b", 1) == 9
    store.events[replaced_key] = {
        "type": "user_message",
        "event_id": 600,
        "turn_index": 3,
        "branch_id": 8,
    }
    store._restore_counters()
    assert store.max_branch_id("a", 3) == 8
    store.close()
    reader = SessionStore.open_readonly(store.path)
    assert [reader.max_branch_id("a", turn) for turn in (1, 3)] == [2, 8]
    assert reader.max_branch_id("missing", 1) == 0
    reader.close()


def test_failed_cold_read_does_not_cache_missing_branches(store, watch):
    _add(store, 1, 5)
    _scan_rows(store)
    watch(store).before_read = _fail_once()
    with pytest.raises(OSError):
        store.max_branch_id("a", 1)
    assert store.max_branch_id("a", 1) == 5


@pytest.mark.parametrize("warm", [True, False], ids=["warm", "cold"])
def test_query_waits_for_a_row_that_is_being_written(store, watch, warm):
    _add(store, 1, 1)
    if warm:
        assert store.max_branch_id("a", 1) == 1
    pause = watch(store).after_write = Pause()
    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(_add, store, 1, 2)
        try:
            assert pause.entered.wait(5)
            reader = pool.submit(store.max_branch_id, "a", 1)
            with pytest.raises(TimeoutError):
                reader.result(timeout=0.02)
        finally:
            pause.release.set()
        writer.result(timeout=5)
        assert reader.result(timeout=5) == 2


@pytest.mark.parametrize("write_fails", [False, True], ids=["written", "failed"])
def test_a_row_added_during_a_cold_scan_is_seen(store, watch, write_fails):
    """The scan does not stop the append, and begins again after it."""
    _add(store, 1, 1)
    _scan_rows(store)
    table = watch(store)
    pause = table.after_read = Pause()
    with ThreadPoolExecutor(max_workers=1) as pool:
        reader = pool.submit(store.max_branch_id, "a", 1)
        try:
            assert pause.entered.wait(5)
            if write_fails:
                table.after_write = _fail
                with pytest.raises(OSError):
                    _add(store, 1, 2)
            else:
                _add(store, 1, 2)
            assert not reader.done()
        finally:
            pause.release.set()
        assert reader.result(timeout=5) == 2
    assert table.scans == 2
    assert store.max_branch_id("a", 1) == 2


@pytest.mark.parametrize(
    ("hook", "written"),
    [("before_write", False), ("after_write", True)],
    ids=["not-written", "written"],
)
@pytest.mark.parametrize("known", ["maxima", "last-turn"])
def test_after_a_failed_write_the_rows_are_asked(store, watch, hook, written, known):
    """Whether the row reached the table is known only by reading it."""
    _add(store, 1, 1)
    _add(store, 1, 10, agent="b")
    if known == "last-turn":
        store._branch_maxima.restore_upper_turn("a", 1)
    else:
        assert store.max_branch_id("a", 1) == 1
    assert store.max_branch_id("a", 2) == 0
    assert store.max_branch_id("b", 1) == 10
    table = watch(store)
    setattr(table, hook, _fail)
    with pytest.raises(OSError):
        _add(store, 2, 7)
    assert store.max_branch_id("a", 2) == (7 if written else 0)
    table.before_read = _fail
    assert store.max_branch_id("b", 1) == 10


def test_subscriber_reenters_query_without_deadlock(store):
    observed = []
    store.subscribe(lambda key, data: observed.append(store.max_branch_id("a", 1)))
    _add(store, 1, 1)
    _add(store, 1, 2)
    assert observed == [1, 2]


def test_cold_maxima_come_from_the_digest_without_reading_rows(
    store, open_store, watch, monkeypatch
):
    monkeypatch.setattr(digest_store, "PERSIST_MIN_EVENTS", 4)
    for turn in range(1, 9):
        _add(store, turn, turn % 3 + 1)
    store.close()
    store = open_store()
    decoded = []
    watch(store).before_read = decoded.extend
    maxima = [store.max_branch_id("a", turn) for turn in range(1, 10)]
    assert maxima == [2, 3, 1, 2, 3, 1, 2, 3, 0]
    # Only the digest's two anchor rows are read, never the whole namespace.
    assert len(decoded) <= 2
    _add(store, 9, 4)
    assert store.max_branch_id("a", 9) == 4


def test_a_digest_that_missed_a_row_does_not_supply_maxima(store, open_store, watch):
    _add(store, 1, 5)
    unreadable, _ = _add(store, 1, 9)
    store.close()
    store = open_store()

    def fail(keys):
        if unreadable.encode() in keys or unreadable in keys:
            raise OSError("unreadable row")

    watch(store).before_read = fail
    assert store.digest_branch_maxima("a") is None
    with pytest.raises(OSError):
        store.max_branch_id("a", 1)


def test_a_row_the_digest_does_not_know_yet_counts():
    """A row is written before the digest hears of it; a read in between must not hand
    its branch out again."""
    index, rows = BranchIndex(), {}
    index.append(rows, "alice:e1", "alice", {"turn_index": 1, "branch_id": 2})
    assert index.maximum(rows, "alice", 1, seed=lambda: {1: 1}) == 2
    assert index.maximum(rows, "alice", 1) == 2


def test_what_was_known_before_a_failed_write_counts():
    class Full(dict):
        def __setitem__(self, key, value):
            raise OSError("disk full")

    index, rows = BranchIndex(), {}
    index.append(rows, "alice:e1", "alice", {"turn_index": 1, "branch_id": 1})
    assert index.maximum(rows, "alice", 1, seed=dict) == 1
    index.append(rows, "alice:e2", "alice", {"turn_index": 1, "branch_id": 2})
    with pytest.raises(OSError):
        index.append(Full(), "alice:e3", "alice", {"turn_index": 1, "branch_id": 3})
    assert index.maximum(rows, "alice", 1, seed=lambda: {1: 1}) == 2
