"""Parent-path identity reuse and legacy ancestry invalidation."""

import random

import pytest

from kohakuterrarium.session.history import branch_paths
from kohakuterrarium.session.history.branch_paths import index_parent_paths
from kohakuterrarium.session.history.replay import resolve_selected_branches
from kohakuterrarium.session.store.events.paths import share_branch_paths


def _baseline(events):
    paths, latest = {}, {}
    for event in events:
        turn, branch, event_id = (
            event.get("turn_index"),
            event.get("branch_id"),
            event.get("event_id"),
        )
        explicit = branch_paths._coerce_path(event.get("parent_branch_path"))
        if isinstance(event_id, int):
            if explicit:
                paths[event_id] = explicit
            elif isinstance(turn, int):
                paths[event_id] = tuple(
                    sorted(
                        ((t, b) for t, b in latest.items() if t < turn),
                        key=lambda pair: pair[0],
                    )
                )
        if (
            isinstance(turn, int)
            and isinstance(branch, int)
            and branch > latest.get(turn, 0)
        ):
            latest[turn] = branch
    return paths


class _UnhashableInt(int):
    __hash__ = None


class TestIndexParentPaths:
    @pytest.mark.parametrize("seed", range(20))
    def test_legacy_explicit_and_duplicate_ids_match_baseline(self, seed):
        rng = random.Random(seed)
        events = [
            {
                "event_id": rng.choice([index, True, 2, None, "bad"]),
                "turn_index": rng.choice([None, 0, 1, 2, 3, 4, 5, "bad"]),
                "branch_id": rng.choice([None, -1, 0, 1, 2, 3, "bad"]),
                "parent_branch_path": rng.choice(
                    [None, [], [[1, 1]], [[1, 2]], [[True, True]], 7]
                ),
            }
            for index in range(1, 50)
        ]
        for projection in (events, events[8:], events[::2]):
            assert index_parent_paths(projection) == _baseline(projection)

    def test_boolean_and_unhashable_integer_paths_keep_original_types(self):
        events = [
            {"event_id": 1, "turn_index": 1, "branch_id": 1},
            {
                "event_id": 2,
                "turn_index": 2,
                "branch_id": 1,
                "parent_branch_path": [[1, 1]],
            },
            {
                "event_id": 3,
                "turn_index": 2,
                "branch_id": 1,
                "parent_branch_path": [[True, True]],
            },
            {
                "event_id": 4,
                "turn_index": 2,
                "branch_id": 1,
                "parent_branch_path": [[1, _UnhashableInt(1)]],
            },
            {"event_id": 5, "turn_index": 3, "branch_id": True},
            {"event_id": 6, "turn_index": 4, "branch_id": 1},
        ]
        paths = index_parent_paths(events)
        assert paths == _baseline(events)
        assert type(paths[2][0][0]) is int
        assert type(paths[3][0][0]) is bool
        assert type(paths[4][0][1]) is _UnhashableInt
        assert type(paths[6][-1][1]) is bool

    def test_equal_explicit_and_legacy_paths_share_immutable_identity(self):
        events = [
            {"event_id": 1, "turn_index": 1, "branch_id": 1},
            {"event_id": 2, "turn_index": 2, "branch_id": 1},
            {"event_id": 3, "turn_index": 2, "branch_id": 1},
            {
                "event_id": 4,
                "turn_index": 2,
                "branch_id": 1,
                "parent_branch_path": [[1, 1]],
            },
            {
                "event_id": 5,
                "turn_index": 2,
                "branch_id": 1,
                "parent_branch_path": [[1, 1]],
            },
        ]
        paths = index_parent_paths(events)
        assert paths[2] == ((1, 1),)
        assert all(paths[event_id] is paths[2] for event_id in range(3, 6))
        events[3]["parent_branch_path"][0][1] = 2
        assert paths[4] == ((1, 1),)
        assert index_parent_paths(events)[4] == ((1, 2),)

    def test_legacy_path_cache_invalidates_only_descendant_turns(self, monkeypatch):
        events = [
            {"event_id": 1, "turn_index": 1, "branch_id": 1},
            {"event_id": 2, "turn_index": 2, "branch_id": 1},
            {"event_id": 3, "turn_index": 3, "branch_id": 1},
            {"event_id": 4, "turn_index": 2, "branch_id": 2},
            {"event_id": 5, "turn_index": 3, "branch_id": 2},
            {"event_id": 6, "turn_index": 1, "branch_id": 2},
            {"event_id": 7, "turn_index": 3, "branch_id": 3},
            {"event_id": 8, "turn_index": 2, "branch_id": 3},
            {"event_id": 9, "turn_index": 3, "branch_id": 4},
        ]
        sorts = 0

        def counted_sort(*args, **kwargs):
            nonlocal sorts
            sorts += 1
            return sorted(*args, **kwargs)

        monkeypatch.setattr(branch_paths, "sorted", counted_sort, raising=False)
        paths = index_parent_paths(events)
        assert paths == {
            1: (),
            2: ((1, 1),),
            3: ((1, 1), (2, 1)),
            4: ((1, 1),),
            5: ((1, 1), (2, 2)),
            6: (),
            7: ((1, 2), (2, 2)),
            8: ((1, 2),),
            9: ((1, 2), (2, 3)),
        }
        assert sorts <= 7


def test_shared_and_separate_path_lists_index_the_same():
    lineage = [[1, 1], [2, 3]]
    shared = [
        {"event_id": n, "turn_index": 3, "branch_id": 1, "parent_branch_path": lineage}
        for n in (1, 2, 3)
    ]
    separate = [dict(e, parent_branch_path=[list(p) for p in lineage]) for e in shared]
    expected = {n: ((1, 1), (2, 3)) for n in (1, 2, 3)}
    assert index_parent_paths(shared) == expected
    assert index_parent_paths(separate) == expected


def test_a_malformed_shared_path_is_dropped_for_every_event_that_carries_it():
    broken = [[1, 1], "not a pair", [2, True]]
    events = [
        {"event_id": n, "turn_index": 3, "branch_id": 1, "parent_branch_path": broken}
        for n in (1, 2)
    ]
    assert index_parent_paths(events) == {
        1: ((1, 1), (2, True)),
        2: ((1, 1), (2, True)),
    }
    empty = [{"event_id": 1, "turn_index": 2, "branch_id": 1, "parent_branch_path": []}]
    assert index_parent_paths(empty) == {1: ()}


def _selected_one_by_one(events, paths, view):
    """The branch of each turn, comparing every path with all that is selected."""
    turns: dict[int, dict[int, tuple]] = {}
    for event in events:
        branches = turns.setdefault(event["turn_index"], {})
        branches.setdefault(event["branch_id"], paths.get(event["event_id"], ()))
    selected: dict[int, int] = {}
    for turn in sorted(turns):
        fits = [
            branch
            for branch, path in turns[turn].items()
            if all(selected.get(t, b) == b for t, b in path)
        ]
        if fits:
            wanted = view.get(turn)
            selected[turn] = wanted if wanted in fits else max(fits)
    return selected


@pytest.mark.parametrize("seed", range(30))
def test_paths_that_grow_from_each_other_read_and_select_as_on_their_own(seed):
    rng = random.Random(seed)
    events, tips = [], [[]]
    for event_id in range(1, 80):
        path = rng.choice(tips[-4:])
        # A turn may be left out, repeated or be one that no event has.
        turn = (path[-1][0] if path else 0) + rng.choice([1, 1, 1, 2, 0])
        branch = rng.choice([1, 1, 2, 3])
        event = {"event_id": event_id, "turn_index": turn, "branch_id": branch}
        if path:
            event["parent_branch_path"] = [list(pair) for pair in path]
            if rng.random() < 0.05:
                event["parent_branch_path"].append(rng.choice([7, [1], ["x", 1]]))
        events.append(event)
        tips.append([*path, [turn, branch]])
    read = list(share_branch_paths(dict(event) for event in events))
    assert read == events
    paths = index_parent_paths(read)
    assert paths == _baseline(events)
    view = {turn: rng.choice([1, 2, 3]) for turn in rng.sample(range(1, 12), 4)}
    for asked in ({}, view):
        assert resolve_selected_branches(read, paths, asked) == _selected_one_by_one(
            events, paths, asked
        )


def test_a_long_run_of_turns_compares_each_turn_once():
    class Counted(dict):
        reads = 0

        def __getitem__(self, turn):
            Counted.reads += 1
            return super().__getitem__(turn)

    selected = Counted()
    selection = branch_paths.GrowingSelection(selected)
    path = ()
    for turn in range(1, 201):
        assert selection.allows(path)
        selected[turn] = 1
        path = (*path, (turn, 1))
    assert Counted.reads < 2 * len(path)
