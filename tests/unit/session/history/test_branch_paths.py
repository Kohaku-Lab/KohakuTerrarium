"""Which branches lie before each event, and which path a branch view names."""

import random

import pytest

from kohakuterrarium.session.history.branch_paths import (
    GrowingSelection,
    index_parent_paths,
)
from kohakuterrarium.session.history.replay import (
    InvalidBranchViewError,
    project_branch_metadata,
    recorded_branch_path,
    resolve_branch_view_strict,
    resolve_live_path,
    resolve_selected_branches,
)
from kohakuterrarium.session.store.events.paths import share_branch_paths
from tests.helpers.sessions.log_rows import row

# ── The path of each event ────────────────────────────────────────


def as_pairs(raw):
    """The pairs of whole numbers in a recorded path; nothing else counts."""
    if not isinstance(raw, (list, tuple)):
        return ()
    return tuple(
        tuple(pair)
        for pair in raw
        if isinstance(pair, (list, tuple))
        and len(pair) == 2
        and all(isinstance(number, int) for number in pair)
    )


def paths_one_by_one(events):
    """Each recorded path, else the newest branch so far of every earlier turn."""
    paths, latest = {}, {}
    for event in events:
        turn, branch = event.get("turn_index"), event.get("branch_id")
        event_id = event.get("event_id")
        if isinstance(event_id, int):
            if explicit := as_pairs(event.get("parent_branch_path")):
                paths[event_id] = explicit
            elif isinstance(turn, int):
                before = (pair for pair in latest.items() if pair[0] < turn)
                paths[event_id] = tuple(sorted(before, key=lambda pair: pair[0]))
        if isinstance(turn, int) and isinstance(branch, int):
            if branch > latest.get(turn, 0):
                latest[turn] = branch
    return paths


@pytest.mark.parametrize("seed", range(20))
def test_recorded_and_missing_paths_are_read_as_one_by_one(seed):
    rng = random.Random(seed)
    events = [
        row(
            rng.choice([index, True, 2, None, "bad"]),
            at=(
                rng.choice([None, 0, True, 1, 2, 3, 4, 5, "bad"]),
                rng.choice([None, -1, 0, True, 1, 2, 3, "bad"]),
            ),
            path=rng.choice([None, [], [[1, 1]], [[1, 2]], [[True, True]], 7]),
        )
        for index in range(1, 50)
    ]
    for part in (events, events[8:], events[::2]):
        assert index_parent_paths(part) == paths_one_by_one(part)


@pytest.mark.parametrize(
    ("raw", "path"),
    [
        ([], ((1, 4),)),
        ("", ((1, 4),)),
        (42, ((1, 4),)),
        ([[1, 1, 2]], ((1, 4),)),
        ([["a", 1]], ((1, 4),)),
        ([[1, 1], [2, 3]], ((1, 1), (2, 3))),
        (((1, 1), (2, 3)), ((1, 1), (2, 3))),
        ([[1, 1], "no pair", [2, 3]], ((1, 1), (2, 3))),
    ],
)
def test_what_is_no_pair_of_numbers_is_left_out_for_every_event(raw, path):
    events = [
        row(1, at=(1, 4)),
        row(2, at=(3, 1), path=raw),
        row(3, at=(3, 1), path=raw),
    ]
    assert index_parent_paths(events) == {1: (), 2: path, 3: path}


def test_equal_paths_are_kept_once_and_apart_from_the_events():
    events = [row(1, at=(1, 1)), row(2, at=(2, 1))]
    events += [row(n, at=(2, 1), path=[[1, 1]]) for n in (3, 4)]
    paths = index_parent_paths(events)
    assert paths[2] == ((1, 1),)
    assert paths[3] is paths[2] and paths[4] is paths[2]
    events[2]["parent_branch_path"][0][1] = 2
    assert paths[3] == ((1, 1),)
    assert index_parent_paths(events)[3] == ((1, 2),)


# ── The branch of each turn ───────────────────────────────────────


def selected_one_by_one(events, paths, view):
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
        recorded = [list(pair) for pair in path] or None
        if recorded and rng.random() < 0.05:
            recorded.append(rng.choice([7, [1], ["x", 1]]))
        events.append(row(event_id, at=(turn, branch), path=recorded))
        tips.append([*path, [turn, branch]])
    read = list(share_branch_paths(dict(event) for event in events))
    assert read == events
    paths = index_parent_paths(read)
    assert paths == paths_one_by_one(events)
    view = {turn: rng.choice([1, 2, 3, 99]) for turn in rng.sample(range(1, 12), 4)}
    for asked in ({}, view):
        assert resolve_selected_branches(read, paths, asked) == selected_one_by_one(
            events, paths, asked
        )


def test_a_long_run_of_turns_compares_each_turn_once():
    class Counted(dict):
        reads = 0

        def __getitem__(self, turn):
            Counted.reads += 1
            return super().__getitem__(turn)

    selected = Counted()
    selection = GrowingSelection(selected)
    path = ()
    for turn in range(1, 201):
        assert selection.allows(path)
        selected[turn] = 1
        path = (*path, (turn, 1))
    assert Counted.reads < 2 * len(path)


# ── A branch view that somebody asked for ─────────────────────────


def ask(event_id, at, path=()):
    return row(event_id, "user_message", at, [list(pair) for pair in path])


# Two answers to the first message, each with a second message behind it.
FORKED = [
    ask(1, (1, 1)),
    ask(2, (1, 2)),
    ask(3, (2, 1), [(1, 1)]),
    ask(4, (2, 2), [(1, 2)]),
]
# Turn 2 was opened by a background result, not by the user.
BACKGROUND = [
    ask(1, (1, 1)),
    row(2, "background_result", (2, 1), [[1, 1]]),
    ask(3, (3, 1), [(1, 1), (2, 1)]),
    ask(4, (3, 2), [(1, 1), (2, 1)]),
]


@pytest.mark.parametrize(
    ("events", "view", "path"),
    [
        (FORKED, None, {1: 2, 2: 2}),
        (FORKED, {2: 1}, {1: 1, 2: 1}),
        (FORKED, {"1": "1"}, {1: 1, 2: 1}),
        (BACKGROUND, {1: 1, 2: 1, 3: 2}, {1: 1, 2: 1, 3: 2}),
        (BACKGROUND, {3: 2}, {1: 1, 2: 1, 3: 2}),
        (BACKGROUND, {3: 1}, {1: 1, 2: 1, 3: 1}),
        (BACKGROUND[:2], {}, {1: 1}),
    ],
)
def test_a_view_is_completed_to_a_whole_path(events, view, path):
    assert resolve_branch_view_strict(events, view) == path


@pytest.mark.parametrize(
    ("events", "view", "reason"),
    [
        (FORKED, [1], "mapping"),
        (FORKED, {"01": 1}, "integers"),
        (FORKED, {1: "01"}, "integers"),
        (FORKED, {True: 1}, "integers"),
        (FORKED, {1: 0}, "positive"),
        (FORKED, {1: -1}, "positive"),
        (FORKED, {1: 99}, "does not exist"),
        (FORKED, {1: 1, 2: 2}, "incompatible"),
        (BACKGROUND, {1: 1, 2: 99, 3: 2}, "does not exist"),
        (BACKGROUND, {2: 1, 3: 9}, "does not exist"),
        (BACKGROUND, {9: 1}, "does not exist"),
        ([ask(1, (2, 1), [(1, 7)])], {2: 1}, "missing"),
    ],
)
def test_a_view_that_names_no_path_is_refused(events, view, reason):
    with pytest.raises(InvalidBranchViewError, match=reason):
        resolve_branch_view_strict(events, view)


ANOTHER_BRANCH = [
    *BACKGROUND[:2],
    row(3, "user_message", (1, 2)),
    row(4, "session_info", (0, 0)),
]
# The second message was taken back; what is behind it was said without one.
REWOUND = [
    ask(1, (1, 1)),
    ask(2, (2, 1), [(1, 1)]),
    row(3, "text_chunk", (2, 2), [[1, 1]]),
]


@pytest.mark.parametrize(
    ("events", "view", "path"),
    [
        (BACKGROUND[:2], None, {1: 1, 2: 1}),
        (BACKGROUND[:2], {1: 1}, {1: 1, 2: 1}),
        (BACKGROUND[:2], {1: 1, 2: 1}, {1: 1, 2: 1}),
        (ANOTHER_BRANCH, None, {1: 2}),
        (ANOTHER_BRANCH, {1: 1}, {1: 1, 2: 1}),
        (REWOUND, None, {1: 1, 2: 2}),
        (REWOUND, {1: 1}, {1: 1, 2: 2}),
        (REWOUND, {1: 1, 2: 1}, {1: 1, 2: 1}),
        (REWOUND, {1: 1, 2: 2}, {1: 1, 2: 2}),
    ],
)
def test_the_live_path_keeps_turns_that_no_user_message_opened(events, view, path):
    assert resolve_live_path(events, view) == path


@pytest.mark.parametrize("background", [1, 2])
def test_a_turn_may_have_a_user_message_on_only_some_branches(background):
    events = [
        row(event_id, "user_message", at, [[1, at[1]]] if at[0] == 2 else [])
        for event_id, at in enumerate([(1, 1), (2, 1), (1, 2), (2, 2)], 1)
    ]
    events[2 * background - 1]["type"] = "text_chunk"
    older, newer = {1: 1, 2: 1}, {1: 2, 2: 2}
    for path in (older, newer):
        assert resolve_branch_view_strict(events, path) == path
        assert resolve_live_path(events, path) == path
    assert resolve_live_path(events, {1: 1}) == older
    assert resolve_live_path(events, {1: 2}) == newer
    assert resolve_live_path(events, None) == newer
    with pytest.raises(InvalidBranchViewError, match="incompatible"):
        resolve_branch_view_strict(events, {1: background, 2: 3 - background})


def test_the_path_to_a_recorded_branch_names_every_turn_before_it():
    assert recorded_branch_path(BACKGROUND, 3, 1) == {1: 1, 2: 1, 3: 1}
    assert recorded_branch_path(BACKGROUND, 2, 1) == {1: 1, 2: 1}
    assert recorded_branch_path(FORKED, 2, 2) == {1: 2, 2: 2}
    with pytest.raises(InvalidBranchViewError, match="branch 9 does not exist"):
        recorded_branch_path(BACKGROUND, 3, 9)


def test_the_choices_of_each_turn_say_where_they_lead_and_which_is_shown():
    def choice(branch, path, selected):
        return {
            "branch_id": branch,
            "parent_branch_paths": [path],
            "selected": selected,
        }

    assert project_branch_metadata(FORKED, {2: 1}) == {
        1: {
            "branches": [choice(1, [], True), choice(2, [], False)],
            "latest": 2,
            "selected": 1,
        },
        2: {
            "branches": [choice(1, [[1, 1]], True), choice(2, [[1, 2]], False)],
            "latest": 2,
            "selected": 1,
        },
    }
