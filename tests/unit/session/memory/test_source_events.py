"""Unit tests for :mod:`kohakuterrarium.session.memory.source_events`."""

import pytest

from kohakuterrarium.session.memory import source_events
from kohakuterrarium.session.memory.index import SessionMemory
from kohakuterrarium.session.memory.source_events import (
    EventTail,
    sourced_events,
    unindexed_events,
)
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "memory.kohakutr")
    store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
    yield store
    store.close(update_status=False)


def _say(store, text):
    store.append_event("alice", "user_input", {"content": text})


def _hits(memory, query):
    return [hit.content for hit in memory.search(query, mode="fts", k=10)]


@pytest.fixture
def rows_read(monkeypatch):
    """Number of event rows each read asked the store for."""
    reads = []
    real = source_events._iter_event_rows

    def counting(table, keys, *args, **kwargs):
        reads.append(len(keys))
        return real(table, keys, *args, **kwargs)

    monkeypatch.setattr(source_events, "_iter_event_rows", counting)
    return reads


class TestUnindexedEvents:
    def test_an_index_update_reads_only_the_events_after_the_cursor(
        self, store, rows_read
    ):
        for n in range(40):
            _say(store, f"old line {n}")
        memory = SessionMemory(store.path, store=store)
        memory.index_events("alice", memory.pending_events("alice"))
        _say(store, "fresh pineapple")

        events = memory.pending_events("alice")
        memory.index_events("alice", events)

        assert rows_read == [2]
        assert len(events) == 41
        assert _hits(memory, "pineapple") == ["fresh pineapple"]
        assert len(_hits(memory, "old")) == 10
        memory.close()

    def test_nothing_new_reads_one_event_and_adds_nothing(self, store, rows_read):
        _say(store, "only line")
        memory = SessionMemory(store.path, store=store)
        memory.index_events("alice", memory.pending_events("alice"))

        assert memory.index_events("alice", memory.pending_events("alice")) == 0
        assert rows_read == [1]
        assert _hits(memory, "only") == ["only line"]
        memory.close()

    def test_an_index_that_must_be_rebuilt_is_rebuilt_from_every_event(self, store):
        for text in ("apple one", "apple two"):
            _say(store, text)
        memory = SessionMemory(store.path, store=store)
        memory.index_events("alice", memory.pending_events("alice"))
        _say(store, "apple three")
        memory._state["alice:cursor:keywords:pending"] = True

        events = memory.pending_events("alice")
        assert isinstance(events, EventTail)
        memory.index_events("alice", events)

        assert sorted(_hits(memory, "apple")) == [
            "apple one",
            "apple three",
            "apple two",
        ]
        memory.close()

    def test_an_unindexed_agent_reads_everything(self, store):
        _say(store, "first")
        _say(store, "second")
        events = unindexed_events(store, "alice", [None])
        assert isinstance(events, list)
        assert [e["content"] for e in events] == ["first", "second"]

    def test_a_cursor_that_no_longer_matches_reads_everything(self, store):
        _say(store, "first")
        _say(store, "second")
        events = unindexed_events(store, "alice", [{"count": 2, "anchor": "stale"}])
        assert isinstance(events, list)
        assert len(events) == 2

    def test_a_cursor_past_the_stored_events_reads_everything(self, store):
        _say(store, "first")
        events = unindexed_events(store, "alice", [{"count": 5, "anchor": "x"}])
        assert isinstance(events, list)
        assert len(events) == 1

    def test_the_oldest_of_several_cursors_sets_where_reading_starts(
        self, store, rows_read
    ):
        for n in range(6):
            _say(store, f"line {n}")
        everything = sourced_events(store, "alice")
        cursors = [
            {"count": 5, "anchor": source_events._anchor(everything[4])},
            {"count": 3, "anchor": source_events._anchor(everything[2])},
        ]
        events = unindexed_events(store, "alice", cursors)
        assert rows_read == [4]
        assert [e["content"] for e in events[3:]] == ["line 3", "line 4", "line 5"]

    def test_the_result_matches_indexing_from_the_whole_list(self, store, tmp_path):
        other = SessionStore(tmp_path / "whole.kohakutr")
        other.init_meta("s", "agent", "", str(tmp_path), ["alice"])
        tailed = SessionMemory(store.path, store=store)
        whole = SessionMemory(other.path, store=other)
        for batch in (["apple one", "pear two"], ["apple three"], ["plum", "apple"]):
            for text in batch:
                _say(store, text)
                _say(other, text)
            tailed.index_events("alice", tailed.pending_events("alice"))
            whole.index_events("alice", sourced_events(other, "alice"))
        for query in ("apple", "pear", "plum"):
            assert sorted(_hits(tailed, query)) == sorted(_hits(whole, query))
        tailed.close()
        whole.close()
        other.close(update_status=False)


class TestEventTail:
    def _tail(self, store, offset):
        for n in range(5):
            _say(store, f"line {n}")
        everything = sourced_events(store, "alice")
        return EventTail(store, "alice", offset, everything[offset:]), everything

    def test_length_indexes_and_slices_past_the_offset_need_no_full_read(
        self, store, monkeypatch
    ):
        tail, everything = self._tail(store, 3)

        def refuse(*args, **kwargs):
            raise AssertionError("read the whole event list")

        monkeypatch.setattr(source_events, "sourced_events", refuse)
        assert len(tail) == 5
        assert tail[3] == everything[3]
        assert tail[-1] == everything[-1]
        assert tail[4:] == everything[4:]
        assert tail[5:] == []

    def test_reaching_before_the_offset_reads_the_whole_list(self, store):
        tail, everything = self._tail(store, 3)
        assert tail[0] == everything[0]
        assert tail[1:4] == everything[1:4]
        assert len(tail) == 5

    def test_iteration_yields_every_event(self, store):
        tail, everything = self._tail(store, 3)
        assert list(tail) == everything
