"""Which namespaces a store has, answered without listing its event keys.

Every correctness test compares the answer with the complete key list.
"""

import sqlite3

import pytest

from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.workspace_move import commit_workspace_move
from kohakuterrarium.terrarium.session.coord import (
    merge_session_stores,
    split_session_store,
)
from tests.helpers.event_keys import listed_namespaces, no_key_list

ATTACHED = "alice:attached:helper:1"
# Key order: a name that starts like another one's keys sorts after it.
NAMES = ["alice", "alice:explorer", ATTACHED, "bob", "terrarium", "Zoé", "a:e5"]


def _write(store, *names, rows=2):
    for row in range(rows):
        for name in names:
            store.append_event(name, "text_chunk", {"content": f"{name} {row}"})


def _check(store):
    listed = listed_namespaces(store)
    assert store.event_namespaces() == listed
    return listed


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    store.init_meta("s", "agent", "", "", ["alice"])
    _write(store, *reversed(NAMES))
    yield store
    store.close()


def test_a_writing_store_answers_without_the_key_list(store, monkeypatch):
    no_key_list(monkeypatch)
    store.append_event("late", "text_chunk", {"content": "still buffered"})
    assert set(store.event_namespaces()) == {*NAMES, "late"}
    assert store.load_meta()["agents"][0] == "alice"
    assert set(store.load_meta()["agents"]) == {
        "alice",
        "alice:explorer",
        "bob",
        "Zoé",
        "a:e5",
        "late",
    }
    assert [a["namespace"] for a in store.discover_attached_agents()] == [ATTACHED]


def test_a_view_of_a_store_open_here_answers_without_the_key_list(store, monkeypatch):
    no_key_list(monkeypatch)
    with SessionReadView(store.path) as view:
        assert view.load_meta()["agents"] == store.load_meta()["agents"]
        store.append_event("late", "text_chunk", {"content": "after the view opened"})
        assert "late" in view.load_meta()["agents"]


def test_order_is_the_order_of_the_keys(store):
    assert set(_check(store)) == set(NAMES)


def test_a_reopened_store_knows_its_namespaces(store):
    before = _check(store)
    store.close()
    again = SessionStore(store.path)
    try:
        assert _check(again) == before
        _write(again, "new")
        assert "new" in _check(again)
    finally:
        again.close()


def test_a_read_only_store_sees_what_another_writer_adds(store):
    store.flush()
    reader = SessionStore.open_readonly(store.path)
    try:
        assert reader.event_namespaces() == listed_namespaces(store)
        _write(store, "added-elsewhere")
        names = _check(store)
        assert "added-elsewhere" in names
        assert reader.event_namespaces() == names
    finally:
        reader.close()


def test_a_fork_has_only_the_namespaces_it_copied(store, tmp_path):
    _, last = store.append_event("bob", "text_chunk", {"content": "kept"})
    _write(store, "after-the-fork")
    child = store.fork(str(tmp_path / "fork.kohakutr"), at_event_id=last)
    try:
        names = _check(child)
        assert "after-the-fork" not in names
        assert set(names) == set(NAMES)
        _write(child, "in-the-child")
        assert "in-the-child" in _check(child)
        assert "in-the-child" not in _check(store)
    finally:
        child.close()


def test_merged_and_split_files_know_their_namespaces(store, tmp_path):
    other = SessionStore(tmp_path / "other.kohakutr")
    other.init_meta("other", "agent", "", "", ["carol"])
    _write(other, "carol", "carol:attached:helper:1")
    merged = merge_session_stores([store, other], str(tmp_path / "merged.kohakutr"))
    try:
        names = _check(merged)
        assert {"alice", "carol", ATTACHED, "carol:attached:helper:1"} <= set(names)
        halves = split_session_store(
            merged, [str(tmp_path / "left.kohakutr"), str(tmp_path / "right.kohakutr")]
        )
        for half in halves:
            _check(half)
            _write(half, "after-the-split")
            assert "after-the-split" in _check(half)
            half.close()
    finally:
        merged.close()
        other.close()


@pytest.mark.parametrize("rows_before", [0, 2])
def test_a_deleted_row_leaves_no_namespace_behind(store, monkeypatch, rows_before):
    _write(store, "mover", "mover:explorer", rows=rows_before)

    def full(_rows):
        raise OSError("disk full")

    monkeypatch.setattr(store.meta, "put_many", full)
    with pytest.raises(OSError, match="disk full"):
        commit_workspace_move(store, "/new", {}, {"mover": "moved"})
    monkeypatch.undo()
    assert ("mover" in _check(store)) is bool(rows_before)


def test_an_old_file_with_shorter_keys_is_read_right(store):
    """Keys whose number has another width than the one written today."""
    path = store.path
    store.close()
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE events SET key = CAST('bob:e' || "
            "SUBSTR(CAST(key AS TEXT), LENGTH('bob:e') + 3) AS BLOB) "
            "WHERE CAST(key AS TEXT) LIKE 'bob:e%'"
        )
        [(count,)] = db.execute(
            "SELECT COUNT(*) FROM events WHERE CAST(key AS TEXT) LIKE 'bob:e0000'"
        )
    db.close()
    assert count == 1
    again = SessionStore(path)
    try:
        assert "bob" in _check(again)
    finally:
        again.close()
