"""Unit tests for :mod:`kohakuterrarium.session.store.events.append`."""

from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.append import WRITTEN_AT_ONCE
from tests.helpers.other_process import events_on_disk
from tests.helpers.wal import wal_commits
from tests.helpers.waiting import wait_until_sync


@pytest.fixture
def store(tmp_path):
    opened = SessionStore(tmp_path / "s.kohakutr")
    yield opened
    opened.close()


def test_append_events_keeps_fields_and_assigns_ids_in_order(store):
    first = store.append_event("a", "text_chunk", {"content": "before"})[1]
    rows = [
        {
            "type": "user_message",
            "content": "greetings everyone",
            "turn_index": 3,
            "event_id": 900,
        },
        {"type": "text_chunk", "content": "yo", "turn_index": 3, "ts": 5.0},
    ]
    placed = []
    count = store.append_events("a", rows, placed=lambda row, i: placed.append(i))
    assert count == 2 and placed == [first + 1, first + 2]
    assert rows[0]["event_id"] == 900
    _, one, two = store.get_events("a")
    assert (one["type"], one["content"], one["event_id"]) == (
        "user_message",
        "greetings everyone",
        first + 1,
    )
    assert (two["ts"], two["turn_index"], two["event_id"]) == (5.0, 3, first + 2)
    assert store.append_event("a", "text_chunk", {"content": "after"})[1] == first + 3


def test_append_events_lets_a_row_refer_to_an_earlier_one(store):
    ids = {}

    def translate(row):
        return {**row, "of": ids.get(row.get("of"))}

    store.append_events(
        "a",
        [{"type": "x", "event_id": 7}, {"type": "x", "event_id": 8, "of": 7}],
        translate=translate,
        placed=lambda row, i: ids.__setitem__(row["event_id"], i),
    )
    first, second = store.get_events("a")
    assert second["of"] == first["event_id"]


# A commit for each row makes a resume of a long session minutes long. The two or three
# beside it are of the block of ids and the branch path.
def test_rows_appended_together_share_a_commit(store):
    seen = []
    store.subscribe(lambda key, data: seen.append(data["n"]))
    before = wal_commits(store)
    store.append_events("a", [{"type": "x", "n": n} for n in range(100)])
    rows = [("a", "x", {"n": n, "event_id": 107 + n}) for n in range(100, 200)]
    store.append_together([*rows[:50], ("a", "x", None), *rows[50:]])
    store.flush()
    assert wal_commits(store) - before <= 8
    assert seen == [e["n"] for e in store.get_events("a")] == list(range(200))
    assert events_on_disk(store.path) == 200


def test_event_ends_covers_buffered_rows(store):
    store.append_event("a", "x", {})
    ends = store.event_ends()
    assert ends["a"] == store.event_seqs("a", 0, 10)[-1] + 1
    assert [e["type"] for _, e in store.iter_events("a", 0, ends["a"])] == ["x"]


@pytest.mark.parametrize("kind", sorted(WRITTEN_AT_ONCE))
def test_what_must_not_be_lost_is_on_disk_when_append_returns(tmp_path, kind):
    path = tmp_path / "s.kohakutr"
    gates_off = {"flush_every_n_events": 0, "flush_every_n_seconds": 0}
    with closing(SessionStore(path, **gates_off)) as store:
        store.append_event("a", "text_chunk", {"content": "before"})
        assert events_on_disk(path) == 0
        store.append_event("a", kind, {"content": "said"})
        assert events_on_disk(path) == 2


def test_other_events_reach_the_disk_together_without_another_append(tmp_path):
    path = tmp_path / "s.kohakutr"
    with closing(SessionStore(path)) as store:
        store.append_event("a", "user_message", {"n": 0})
        before = wal_commits(store)
        for n in range(1, 50):
            store.append_event("a", "x", {"n": n})
        wait_until_sync(lambda: events_on_disk(path) == 50, what="the others")
        assert wal_commits(store) - before <= 25


def _switch_in_turn(path):
    path[-1] = (2, 3)


def _edit_an_earlier_turn(path):
    del path[1:]


def _go_on(path):
    path.append((3, 1))


def _change_a_pair_in_place(path):
    path[:] = [list(pair) for pair in path]
    yield
    path[0][1] = 2


@pytest.mark.parametrize(
    "change", [_switch_in_turn, _edit_an_earlier_turn, _go_on, _change_a_pair_in_place]
)
def test_a_path_changed_after_the_append_changes_only_later_events(store, change):
    heard, expected = [], []
    store.subscribe(lambda _key, event: heard.append(event))
    paths = {"a": [(1, 1), (2, 1)], "b": [(1, 4)]}

    def append_for_both():
        for name in ("a", "b", "a"):
            store.append_event(name, "x", {}, parent_branch_path=paths[name])
            expected.append((name, [list(pair) for pair in paths[name]]))

    append_for_both()
    for _ in change(paths["a"]) or ():
        append_for_both()
    append_for_both()
    assert [event["parent_branch_path"] for event in heard] == [p for _, p in expected]
    for name in paths:
        assert [event["parent_branch_path"] for event in store.get_events(name)] == [
            path for owner, path in expected if owner == name
        ]
