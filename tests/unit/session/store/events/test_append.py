"""Unit tests for :mod:`kohakuterrarium.session.store.events.append`."""

import threading
from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.append import WRITTEN_AT_ONCE
from tests.helpers.other_process import events_on_disk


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


def test_append_events_is_one_commit_and_notifies_each_row(store, monkeypatch):
    commits, seen = [], []
    commit = store._flush._commit
    monkeypatch.setattr(store._flush, "_commit", lambda: (commits.append(1), commit()))
    store.subscribe(lambda key, data: seen.append((key, data["n"])))
    store.append_events("a", [{"type": "x", "n": n} for n in range(100)])
    assert commits == [1]
    assert [n for _, n in seen] == list(range(100))
    assert len({key for key, _ in seen}) == 100


def test_rows_wait_for_the_gate_like_single_events_without_commit(store, monkeypatch):
    commits, seen = [], []
    commit = store._flush._commit
    monkeypatch.setattr(store._flush, "_commit", lambda: (commits.append(1), commit()))
    monkeypatch.setattr(store._flush, "_every_n", 4)
    monkeypatch.setattr(store._flush, "_every_seconds", 0)
    store.subscribe(lambda key, data: seen.append(data["n"]))
    store.append_events(
        "a", [{"type": "x", "n": 0}, {"type": "x", "n": 1}], commit=False
    )
    assert (commits, seen, store._unflushed_event_count) == ([], [0, 1], 2)
    rows = [{"type": "x", "n": n, "turn_index": 3} for n in (2, 3)]
    store.append_events("a", rows, commit=False)
    assert commits == [1] and store._unflushed_event_count == 0
    kept = store.get_events("a")
    assert [e["n"] for e in kept] == [0, 1, 2, 3]
    assert [e.get("spawned_in_turn") for e in kept] == [None, None, 3, 3]


def test_append_together_is_one_commit_and_leaves_out_a_bad_row(store, monkeypatch):
    commits, seen = [], []
    commit = store._flush._commit
    monkeypatch.setattr(store._flush, "_commit", lambda: (commits.append(1), commit()))
    monkeypatch.setattr(store._flush, "_every_n", 4)
    monkeypatch.setattr(store._flush, "_every_seconds", 0)
    store.subscribe(lambda key, data: seen.append(key))
    rows = [("a", "x", {"n": n, "event_id": 7 + n}) for n in range(100)]
    store.append_together([*rows[:50], ("a", "x", None), *rows[50:], ("b", "y", {})])
    assert commits == [1]
    assert [(e["n"], e["event_id"]) for e in store.get_events("a")] == [
        (n, 7 + n) for n in range(100)
    ]
    assert [e["event_id"] for e in store.get_events("b")] == [107]
    assert len(seen) == 101
    # Fewer rows than the count gate stay buffered, as single events do.
    commits.clear()
    store.append_together([("a", "x", {})])
    assert commits == [] and store._unflushed_event_count == 1
    store.append_event("a", "x", {})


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
        done, counts = threading.Event(), []
        commit = store._flush._commit

        def committed():
            counts.append(store._unflushed_event_count)
            commit()
            done.set()

        store._flush._commit = committed
        with store._flush.lock:
            for n in range(50):
                store.append_event("a", "x", {"n": n})
        assert done.wait(5)
        assert sum(counts) == 50 and len(counts) <= 2
        assert events_on_disk(path) == 50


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
