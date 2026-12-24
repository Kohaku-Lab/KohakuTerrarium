"""Equal branch paths are one object, however many events carry them."""

import pytest

import kohakuterrarium.session.store.events.paths as paths_module
import kohakuterrarium.session.store.events.read as read_module


@pytest.fixture
def reopened(store, open_store):
    """A store whose events have the given paths, opened again."""

    def reopened(paths):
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
        return open_store()

    return reopened


def test_equal_branch_paths_are_read_as_one_shared_list(reopened):
    long = [(turn, 1) for turn in range(1, 40)]
    given = [long, long, None, long[:5], long]
    store = reopened(given)
    events = store.get_events("alice")
    paths = [event.get("parent_branch_path") for event in events]
    assert paths == [path and [list(pair) for pair in path] for path in given]
    assert paths[0] is paths[1] is paths[4]
    assert [event["content"] for event in events] == ["t1", "t2", "t3", "t4", "t5"]
    # Another read has lists of its own.
    assert store.get_events("alice")[0]["parent_branch_path"] is not paths[0]


def test_a_run_of_events_with_one_path_freezes_it_once(reopened, monkeypatch):
    long = [(turn, 1) for turn in range(1, 200)]
    store = reopened([long] * 60 + [long[:3]] * 60)
    frozen = []
    original = paths_module.freeze_path

    def counting(value):
        frozen.append(len(value))
        return original(value)

    monkeypatch.setattr(paths_module, "freeze_path", counting)
    monkeypatch.setattr(read_module, "freeze_path", counting)
    rows = store.get_event_fields("alice", ("content", "parent_branch_path"))
    assert [row["content"] for row in rows] == [f"t{i}" for i in range(1, 121)]
    assert rows[0]["parent_branch_path"] is rows[59]["parent_branch_path"]
    assert rows[0]["parent_branch_path"] == tuple(long)
    assert rows[60]["parent_branch_path"] == tuple(long[:3])
    # One read hands a path over in a few chunks, never once per event.
    assert len(frozen) <= 12


@pytest.mark.parametrize(
    ("value", "frozen"),
    [
        ([], ()),
        ([[1, 1], [2, 1]], ((1, 1), (2, 1))),
        ([[1, [2, 3]], 4], ((1, (2, 3)), 4)),
        ([[], [1]], ((), (1,))),
        ([1, "a", None], (1, "a", None)),
        ([[1, 1], (2, 1)], ((1, 1), (2, 1))),
        ([[{"a": 1}]], (({"a": 1},),)),
    ],
)
def test_freeze_path_turns_every_nested_list_into_a_tuple(value, frozen):
    assert paths_module.freeze_path(value) == frozen
