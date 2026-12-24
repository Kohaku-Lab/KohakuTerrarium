"""The index follows what happens to the files of the sessions."""

import os
from pathlib import Path

import pytest

from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence import session_index as pkg
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
    close_session_index,
)
from kohakuterrarium.studio.persistence.session_index.hooks import push_index_update
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
    reconcile,
)


@pytest.fixture(autouse=True)
def _reset_singleton():
    pkg._reset_singleton_for_tests()
    yield
    pkg._reset_singleton_for_tests()


def _create_session(folder: Path, name: str, *, preview: str) -> Path:
    path = folder / f"{name}.kohakutr"
    store = SessionStore(str(path))
    try:
        store.init_meta(f"sid-{name}", "agent", "/p.yaml", "/w", ["alice"])
        store.append_event("alice", "user_input", {"content": preview})
        store.flush()
    finally:
        store.close(update_status=False)
    return path


class _Agent:
    controller = session = None
    _turn_index = _branch_id = 1
    _parent_branch_path: list = []


async def test_a_last_turn_that_failed_is_listed_until_the_next_one(tmp_path):
    path = _create_session(tmp_path, "alice", preview="hello")
    store = SessionStore(str(path))
    index = get_session_index_default(tmp_path)
    out = SessionOutput("alice", store, _Agent())

    async def turn(**error) -> tuple[bool, bool]:
        await out.on_processing_start()
        if error:
            out.on_activity_with_metadata("processing_error", "", error)
        await out.on_processing_end()
        await out.drain()
        pushed = push_index_update(store, index)
        return pushed.last_turn_failed, read_entry_from_disk(path).last_turn_failed

    try:
        assert await turn(error_type="APIError") == (True, True)
        assert index.list().rows[0]["last_turn_failed"]
        assert await turn(error_type="Stopped", stopped=True) == (False, False)
        assert await turn(error_type="CompactError") == (False, False)
        assert await turn(error_type="APIError") == (True, True)
        assert await turn() == (False, False)
    finally:
        await out.stop()
        store.close()
        close_session_index()


def test_only_changed_files_are_read_again(tmp_path):
    for number in range(5):
        _create_session(tmp_path, f"s{number}", preview=f"preview {number}")
    index = get_session_index_default(tmp_path)
    assert index.list().total == 5
    changed = tmp_path / "s2.kohakutr"
    later = changed.stat().st_mtime + 100
    os.utime(changed, (later, later))
    report = reconcile(index, tmp_path, full=False)
    assert (report.read, report.total) == (1, 5)
    close_session_index()
