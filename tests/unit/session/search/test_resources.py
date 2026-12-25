"""The index keeps its session file taken until every native handle is released."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import kohakuterrarium.session.search.index as memory_module
import kohakuterrarium.session.search.resources as resources_module
from kohakuterrarium.session.occupancy.gate import GATE, try_fast
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.resources import IndexResources
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.handles import dispose, is_disposed

from tests.unit.session.search.former_index import write_former_index

UNCERTAIN = "legacy_release_uncertain"


def refusal(path):
    """Why nobody may replace the file now; None when somebody could."""
    attempt = try_fast(path, eligible=True)
    if attempt.lease is None:
        return attempt.reason
    attempt.lease.finish(source_released=True)
    return None


@pytest.fixture
def path(tmp_path):
    return tmp_path / "memory.kohakutr"


@pytest.fixture
def memory(path):
    memory = HistoryIndex(str(path))
    handles = [memory._keywords._vault, memory._state, memory._vectors._vault]
    yield memory
    memory.close()
    for handle in handles:
        dispose(handle)


def test_an_index_and_a_store_hold_the_file_each_for_itself(path, memory):
    store = SessionStore(path)
    try:
        assert GATE.snapshot(path).legacy_active == 2
        memory.index_events("a", [{"type": "user_input", "content": "needle"}])
        assert memory.search("needle")
    finally:
        store.close(update_status=False)
    assert refusal(path) == "legacy_enrolled"
    memory.close()
    assert refusal(path) is None


def test_nothing_is_opened_after_the_close(path, memory):
    del memory._keywords._vault._vault
    memory.close()
    with pytest.raises(RuntimeError, match="closed"):
        memory._resources.open(memory_module.TextVault, str(path), table="extra")
    assert refusal(path) is None


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt])
@pytest.mark.parametrize("failed", ["keywords", "state", "vectors", "dropped-alone"])
def test_a_handle_that_could_not_be_released_is_tried_again(
    path, memory, monkeypatch, failed, failure
):
    tables = [memory._keywords._vault, memory._state, memory._vectors._vault]
    handle = tables[{"state": 1, "vectors": 2}.get(failed, 0)]

    def failing(asked):
        if asked is handle:
            raise failure("dispose failed")
        return dispose(asked)

    with monkeypatch.context() as patch:
        patch.setattr(resources_module, "dispose", failing)
        if failed == "dropped-alone":
            with pytest.raises(failure):
                memory._resources.drop(handle)
        elif failure is KeyboardInterrupt:
            with pytest.raises(KeyboardInterrupt):
                memory.close()
        else:
            memory.close()
    assert not is_disposed(handle)
    assert refusal(path) is not None
    memory.close()
    memory.close()
    assert all(is_disposed(table) for table in tables)
    assert refusal(path) == UNCERTAIN


@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_a_table_whose_own_close_fails_leaves_the_file_uncertain(
    path, memory, monkeypatch, failure
):
    close = memory._state.close

    def failing():
        close()
        raise failure("state cleanup failed")

    monkeypatch.setattr(memory._state, "close", failing)
    if failure is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt):
            memory.close()
    else:
        memory.close()
    monkeypatch.undo()
    memory.close()
    assert is_disposed(memory._state) and is_disposed(memory._keywords._vault)
    assert refusal(path) == UNCERTAIN
    assert GATE.snapshot(path).legacy_active == 0


def test_an_index_that_opens_halfway_releases_what_it_had(path, monkeypatch):
    opened, reasons = [], []
    make = memory_module.KVault

    def open_state(*args, **kwargs):
        reasons.append(try_fast(path, eligible=True).reason)
        opened.append(make(*args, **kwargs))
        return opened[-1]

    def fail(*args, **kwargs):
        raise OSError("native open failed")

    monkeypatch.setattr(memory_module, "KVault", open_state)
    monkeypatch.setattr(memory_module, "TextVault", fail)
    with pytest.raises(OSError, match="native open failed"):
        HistoryIndex(str(path))
    assert reasons == ["legacy_enrolled"]
    assert is_disposed(opened[0])
    assert refusal(path) == UNCERTAIN
    assert GATE.snapshot(path).legacy_active == 0


@pytest.mark.parametrize("cause", ["none", "chained", "itself", "in-a-circle"])
def test_the_first_error_is_told_when_cleaning_up_fails_too(path, monkeypatch, cause):
    primary, cleanup = OSError("primary"), KeyboardInterrupt("cleanup")
    root = primary if cause in ("none", "itself") else ValueError("root")
    if cause != "none":
        primary.__cause__ = root
    if cause == "in-a-circle":
        root.__cause__ = primary
    close = IndexResources.close

    def fail_open(self, db_path):
        raise primary

    def fail_close(self):
        close(self)
        raise cleanup

    monkeypatch.setattr(HistoryIndex, "_open_indexes", fail_open)
    monkeypatch.setattr(IndexResources, "close", fail_close)
    with pytest.raises(OSError) as caught:
        HistoryIndex(str(path))
    assert caught.value is primary and root.__cause__ is cleanup
    assert root is primary or primary.__cause__ is root
    assert not GATE.snapshot(path).registered


def test_removing_the_former_index_releases_its_handles(path):
    write_former_index(path, {"a": ["old text"]}, vectors={"old text": [1, 0, 0]})
    memory = HistoryIndex(str(path))
    try:
        own = len(memory._resources._handles)
        assert memory.get_stats()["fts_blocks"] == 1
        former = memory._resources._handles[own:]
        assert former
        memory.index_events("a", [{"type": "user_input", "content": "new text"}])
        assert all(is_disposed(handle) for handle in former)
        assert len(memory._resources._handles) == own
    finally:
        memory.close()
    assert refusal(path) is None


@pytest.mark.parametrize("during", ["open", "close"])
def test_the_file_stays_taken_while_a_handle_is_under_way(path, memory, during):
    entered, release = threading.Event(), threading.Event()
    opened = []

    def held(work):
        def run(*args, **kwargs):
            entered.set()
            assert release.wait(5)
            return work(*args, **kwargs)

        return run

    with ThreadPoolExecutor(max_workers=2) as executor:
        if during == "open":
            make = held(memory_module.KVault)
            tasks = [
                executor.submit(memory._resources.open, make, str(path), table="lazy")
            ]
            opened = tasks[:]
        else:
            memory._state.close = held(memory._state.close)
            tasks = [executor.submit(memory.close)]
        try:
            assert entered.wait(5)
            if during == "open":
                tasks.append(executor.submit(memory.close))
            assert refusal(path) == "legacy_enrolled"
            assert not tasks[-1].done()
        finally:
            release.set()
            for task in tasks:
                task.result(timeout=5)
    assert all(is_disposed(task.result()) for task in opened)
    assert refusal(path) is None
