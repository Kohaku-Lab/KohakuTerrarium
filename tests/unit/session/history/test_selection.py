"""Which events belong to the shown branch of every turn."""

import copy
import random

import pytest

from kohakuterrarium.session.history.replay import (
    collect_branch_metadata,
    collect_user_groups,
    index_parent_paths,
    resolve_selected_branches,
    select_live_event_ids,
)
from kohakuterrarium.session.history.selection import SelectionCompatibility
from tests.helpers.sessions.log_rows import exchange, row


def live_one_by_one(events, view, paths):
    """The shown events, each compared on its own with the branches before its turn."""
    selected = resolve_selected_branches(events, paths, view)
    live = set()
    for event in events:
        turn, branch = event.get("turn_index"), event.get("branch_id")
        event_id = event.get("event_id")
        if not isinstance(event_id, int):
            continue
        if isinstance(turn, int) and isinstance(branch, int):
            path = paths.get(event_id, ())
            if selected.get(turn) != branch or any(
                t < turn and selected.get(t, b) != b for t, b in path
            ):
                continue
        live.add(event_id)
    return live


@pytest.mark.parametrize("seed", range(40))
def test_any_log_and_view_shows_the_same_as_event_by_event(seed):
    rng = random.Random(seed)
    raw_paths = [None, [], "bad", 7, [[1, 1]], [[1, 2]], [[True, True]], [[9, 2]]]
    events = [
        row(
            rng.choice([index, index, True, None, "invalid"]),
            at=(
                rng.choice([None, False, True, 1, 2, 3, 4, "2"]),
                rng.choice([None, False, True, 1, 2, 3, "1"]),
            ),
            path=copy.deepcopy(rng.choice(raw_paths)),
        )
        for index in range(1, 21)
    ]
    for part in (events, events[4:], events[::2]):
        paths = index_parent_paths(part)
        for view in (None, {}, {1: 1}, {1: 2}, {2: 1}, {1: True, 3: 2}, {"2": 1}):
            before = copy.deepcopy((part, paths, view))
            expected = live_one_by_one(part, view, paths)
            for given in (None, paths):
                found = select_live_event_ids(
                    iter(part), branch_view=view, parent_paths=given
                )
                assert found == expected, (view, given)
            assert (part, paths, view) == before


FORKED = [
    *exchange(0, (0, 1), [], "0"),
    row(2, "user_message", (1, 1), [(0, 1)]),
    row(3, "user_message", (1, 2), [(0, 1)]),
]
BEHIND_FIRST = row(4, "user_message", (2, 1), [(0, 1), (1, 1)])
BEHIND_SECOND = row(4, "user_message", (2, 1), [(0, 1), (1, 2)])


@pytest.mark.parametrize(
    ("events", "view", "live"),
    [
        ([row(0, "user_message"), row(1, "text_chunk")], None, {0, 1}),
        (FORKED, None, {0, 1, 3}),
        (FORKED, {1: 1}, {0, 1, 2}),
        (FORKED, {1: 99}, {0, 1, 3}),
        ([*FORKED, BEHIND_FIRST], None, {0, 1, 3}),
        ([*FORKED, BEHIND_FIRST], {1: 1}, {0, 1, 2, 4}),
        ([*FORKED, BEHIND_SECOND], None, {0, 1, 3, 4}),
    ],
)
def test_the_newest_or_the_asked_branch_is_shown(events, view, live):
    assert select_live_event_ids(events, branch_view=view) == live


def test_a_part_of_an_old_log_is_read_by_its_own_order():
    events = [row(1, at=(1, 2)), row(2, at=(1, 1)), row(3, at=(2, 1))]
    assert select_live_event_ids(events, branch_view={1: 1}) == {2}
    assert select_live_event_ids(events[1:], branch_view={1: 1}) == {2, 3}


def test_the_branches_of_a_turn_are_grouped_by_what_the_user_asked():
    events = [
        *(
            row(n, "user_message", (1, branch), [], content=content)
            for n, branch, content in (
                (1, 1, "hello"),
                (2, 2, "hello"),
                (3, 3, "edited"),
            )
        ),
        row(4, "text_chunk", (1, 1), [], content="hi"),
        row(5, "token_usage", tokens=5),
        row(6, "user_message", (2, 1), [[1, 3]], content="on"),
        row(7, "user_message", (2, 2), [[1, 1]], content="elsewhere"),
    ]
    assert collect_branch_metadata(events) == {
        1: {
            "branches": [1, 2, 3],
            "latest_branch": 3,
            "events_by_branch": {1: [1, 4], 2: [2], 3: [3]},
        },
        2: {"branches": [1], "latest_branch": 1, "events_by_branch": {1: [6]}},
    }
    groups = [
        {"content": "hello", "branches": [1, 2]},
        {"content": "edited", "branches": [3]},
    ]
    for view, shown in ((None, 1), ({1: 2}, 0)):
        first = collect_user_groups(events, branch_view=view)[1]
        assert first == {"groups": groups, "selected_group_idx": shown}


@pytest.mark.parametrize("seed", range(20))
def test_a_run_of_paths_answers_like_each_path_alone(seed):
    """Extended, shortened and forked paths, in the order a log gives them."""
    rng = random.Random(seed)
    selected = {turn: rng.randint(1, 2) for turn in range(1, 30) if rng.random() < 0.9}
    run = SelectionCompatibility(selected)
    path = ()
    outcomes = set()
    for _ in range(200):
        match rng.randint(0, 9):
            case 0:
                path = path[: rng.randint(0, len(path))]
            case 1 if path:
                at = rng.randrange(len(path))
                turn, branch = path[at]
                path = (*path[:at], (turn, 3 - branch), *path[at + 1 :])
            case _:
                turn = len(path) + 1
                path = (*path, (turn, selected.get(turn, 1)))
        path = tuple(tuple(pair) for pair in path[-40:])
        if not path:
            continue
        turn = rng.randint(1, len(path) + 1)
        alone = all(
            selected.get(earlier, branch) == branch
            for earlier, branch in path
            if earlier < turn
        )
        assert run.matches(path, turn) is alone
        outcomes.add(alone)
    assert outcomes == {True, False}


def test_a_long_log_compares_the_branch_of_each_turn_once(monkeypatch):
    compared = []
    compare = SelectionCompatibility._pair_conflict
    monkeypatch.setattr(
        SelectionCompatibility,
        "_pair_conflict",
        lambda self, pair: compared.append(pair) or compare(self, pair),
    )
    compatibility = SelectionCompatibility(dict.fromkeys(range(1, 201), 1))
    path = ()
    for turn in range(1, 201):
        path = (*path, (turn, 1))
        assert compatibility.matches(path, turn + 1)
    assert len(compared) <= 200
