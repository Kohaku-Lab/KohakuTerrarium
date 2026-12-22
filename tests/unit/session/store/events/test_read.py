"""Unit tests for :mod:`kohakuterrarium.session.store.events.read`."""

import pytest

import kohakuterrarium.session.store.events.paths as paths_module
import kohakuterrarium.session.store.events.read as read_module
from kohakuterrarium.session.store import SessionStore


def _reopened(tmp_path, paths):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    for turn, parent in enumerate(paths, start=1):
        store.append_event(
            "alice",
            "text_chunk",
            {"content": f"t{turn}"},
            turn_index=turn,
            branch_id=1,
            parent_branch_path=parent,
        )
    store.close()
    return SessionStore(path)


def test_equal_branch_paths_are_read_as_one_shared_list(tmp_path):
    long = [(turn, 1) for turn in range(1, 40)]
    store = _reopened(tmp_path, [long, long, None, long[:5], long])
    try:
        events = store.get_events("alice")
        paths = [event.get("parent_branch_path") for event in events]
        assert [[tuple(pair) for pair in path or []] for path in paths] == [
            long,
            long,
            [],
            long[:5],
            long,
        ]
        assert paths[0] is paths[1] is paths[4]
        assert paths[3] is not paths[0]
        assert all(type(path) is list for path in paths if path)
        assert [event["content"] for event in events] == [
            "t1",
            "t2",
            "t3",
            "t4",
            "t5",
        ]
    finally:
        store.close()


def test_each_read_gets_its_own_shared_lists(tmp_path):
    path = [(1, 1), (2, 1)]
    store = _reopened(tmp_path, [path, path])
    try:
        first = store.get_events("alice")
        second = store.get_events("alice")
        assert first[0]["parent_branch_path"] is first[1]["parent_branch_path"]
        assert first[0]["parent_branch_path"] is not second[0]["parent_branch_path"]
    finally:
        store.close()


def test_a_run_of_events_with_one_path_freezes_it_once(tmp_path, monkeypatch):
    long = [(turn, 1) for turn in range(1, 200)]
    store = _reopened(tmp_path, [long] * 60 + [long[:3]] * 60)
    frozen = []
    original = paths_module.freeze_path

    def counting(value):
        frozen.append(len(value))
        return original(value)

    monkeypatch.setattr(paths_module, "freeze_path", counting)
    monkeypatch.setattr(read_module, "freeze_path", counting)
    try:
        rows = store.get_event_fields("alice", ("content", "parent_branch_path"))
        assert [row["content"] for row in rows] == [f"t{i}" for i in range(1, 121)]
        assert rows[0]["parent_branch_path"] is rows[59]["parent_branch_path"]
        assert rows[0]["parent_branch_path"] == tuple(long)
        assert rows[60]["parent_branch_path"] == tuple(long[:3])
        # One read hands a path over in a few chunks, never once per event.
        assert len(frozen) <= 12
    finally:
        store.close()


@pytest.mark.parametrize(
    "value",
    [
        [],
        [[1, 1], [2, 1]],
        [[1, [2, 3]], 4],
        [[], [1]],
        [1, "a", None],
        [[1, 1], (2, 1)],
        [[{"a": 1}]],
    ],
)
def test_freeze_path_turns_every_nested_list_into_a_tuple(value):
    def frozen(item):
        return tuple(frozen(x) for x in item) if isinstance(item, list) else item

    assert paths_module.freeze_path(value) == frozen(value)
