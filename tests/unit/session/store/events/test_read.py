"""Unit tests for :mod:`kohakuterrarium.session.store.events.read`."""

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
