"""Unit tests for :mod:`kohakuterrarium.session.store.text_index`."""

import sqlite3
from contextlib import closing

import pytest

import kohakuterrarium.session.store.text_index as text_index
from kohakuterrarium.core.memory.model import CHANGED_EVENT
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def path(tmp_path):
    return tmp_path / "s.kohakutr"


@pytest.fixture
def store(path):
    with closing(SessionStore(path)) as opened:
        yield opened


def _found(store, query):
    return [hit["meta"] for hit in store.search(query, k=50)]


def test_a_hit_tells_where_the_text_stands(store):
    _, event_id = store.append_event("a", "user_input", {"content": "a green axolotl"})
    store.append_event("b", "tool_result", {"output": "a blue axolotl"})
    store.save_channel_message("ops", {"sender": "b", "content": "axolotl sighted"})
    found = {meta["type"]: meta for meta in _found(store, "axolotl")}
    assert found["user_input"] == {
        "event_key": "a:e000000",
        "agent": "a",
        "type": "user_input",
        "event_id": event_id,
    }
    assert found["tool_result"]["agent"] == "b"
    assert found["channel"] == {
        "channel_key": "ops:m000000",
        "channel": "ops",
        "sender": "b",
        "type": "channel",
    }


def test_each_search_reads_only_what_is_new(store, monkeypatch):
    monkeypatch.setattr(text_index, "STEP", 3)
    for n in range(10):
        store.append_event("a", "x", {"content": f"needle number {n}"})
    assert len(_found(store, "needle")) == 10
    read = []
    original = store.get_events_at_seqs

    def reading(agent, seqs):
        read.extend(seqs)
        return original(agent, seqs)

    monkeypatch.setattr(store, "get_events_at_seqs", reading)
    assert len(_found(store, "needle")) == 10 and read == []
    store.append_event("a", "x", {"content": "one more needle"})
    store.append_event("c", "x", {"content": "a needle elsewhere"})
    assert len(_found(store, "needle")) == 12 and read == [10, 0]


def test_short_and_missing_texts_are_not_indexed(store):
    store.append_event("a", "x", {"content": "needle"})
    store.append_event("a", "x", {"content": [{"type": "text", "text": "needle here"}]})
    store.append_event("a", "x", {})
    store.append_event("a", CHANGED_EVENT, {"text": "a needle in a note"})
    store.save_channel_message("ops", {"sender": "b", "content": "needle"})
    assert _found(store, "needle") == []


def test_the_history_is_found_again_without_anything_of_it_in_the_file(path):
    with closing(SessionStore(path)) as store:
        store.append_event("a", "x", {"content": "a lasting needle"})
        assert len(_found(store, "needle")) == 1
    with closing(sqlite3.connect(path)) as db:
        names = [row[0] for row in db.execute("SELECT name FROM sqlite_master")]
    assert not [name for name in names if name.startswith("fts")]
    for read_only in (True, False):
        with closing(SessionStore(path, read_only=read_only)) as again:
            assert len(_found(again, "needle")) == 1


def test_a_failed_search_is_logged_and_empty(store, caplog):
    store.append_event("a", "x", {"content": "needle in a haystack"})
    store._text_index.search = None
    assert store.search("needle") == []
    assert "Session search failed" in caplog.text


def test_closing_the_store_drops_the_index(path):
    store = SessionStore(path)
    store.append_event("a", "x", {"content": "needle in a haystack"})
    store.search("needle")
    index = store._text_index
    store.close()
    assert index._fts is None and index._events == {}
