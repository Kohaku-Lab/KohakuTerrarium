"""Unit tests for :mod:`kohakuterrarium.session.store.events.append`."""

import sqlite3
import threading
from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.append import WRITTEN_AT_ONCE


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
    assert [hit["meta"]["event_id"] for hit in store.search("greetings everyone")] == [
        first + 1
    ]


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
    flush = store._flush.flush
    monkeypatch.setattr(store._flush, "flush", lambda: (commits.append(1), flush())[1])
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


def _on_disk(path):
    """The events another process would read."""
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT count(*) FROM events").fetchone()[0]


@pytest.mark.parametrize("kind", sorted(WRITTEN_AT_ONCE))
def test_what_must_not_be_lost_is_on_disk_when_append_returns(tmp_path, kind):
    path = tmp_path / "s.kohakutr"
    gates_off = {"flush_every_n_events": 0, "flush_every_n_seconds": 0}
    with closing(SessionStore(path, **gates_off)) as store:
        store.append_event("a", "text_chunk", {"content": "before"})
        assert _on_disk(path) == 0
        store.append_event("a", kind, {"content": "said"})
        assert _on_disk(path) == 2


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
        assert _on_disk(path) == 50
