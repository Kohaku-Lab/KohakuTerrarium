"""Unit tests for :mod:`kohakuterrarium.session.search.source_events`."""

import pytest

from kohakuterrarium.session.search import source_events
from kohakuterrarium.session.search.source_events import (
    ListedEvents,
    StoredEvents,
    sourced_events,
)
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "memory.kohakutr")
    store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
    for n in range(6):
        store.append_event("alice", "user_input", {"content": f"line {n}"})
    yield store
    store.close(update_status=False)


def test_a_range_reads_only_its_own_rows(store, monkeypatch):
    asked = []
    real = source_events._iter_event_rows

    def counting(table, keys, *args, **kwargs):
        asked.append(len(keys))
        return real(table, keys, *args, **kwargs)

    monkeypatch.setattr(source_events, "_iter_event_rows", counting)
    events = StoredEvents(store, "alice")
    assert len(events) == 6
    assert [e["content"] for e in events.read(2, 4)] == ["line 2", "line 3"]
    assert [e["content"] for e in events.read(5, 99)] == ["line 5"]
    assert events.read(6, 9) == []
    assert asked[:2] == [2, 1]


def test_a_range_equals_the_same_part_of_the_whole_history(store):
    whole = sourced_events(store, "alice")
    part = StoredEvents(store, "alice").read(1, 5)
    assert part == whole[1:5]
    assert [e.source_ref for e in part] == [e.source_ref for e in whole[1:5]]


def test_an_unreadable_row_keeps_its_position(store):
    store.flush()
    store.events["alice:e000002"] = "not an event"
    events = StoredEvents(store, "alice").read(1, 4)
    assert [e.get("content") for e in events] == ["line 1", None, "line 3"]
    assert events[2].source_ref == "alice:e000003"


def test_an_agent_without_events_is_empty(store):
    events = StoredEvents(store, "nobody")
    assert len(events) == 0 and events.read(0, 5) == []


def test_a_list_is_sourced_when_every_event_is(store):
    whole = sourced_events(store, "alice")
    assert ListedEvents(whole).sourced
    assert not ListedEvents([*whole, {"type": "text"}]).sourced
    assert ListedEvents(whole).read(1, 3) == whole[1:3]
