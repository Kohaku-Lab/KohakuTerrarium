"""Unit tests for :mod:`kohakuterrarium.session.store.events.former_names`."""

import pytest

from kohakuterrarium.session.readonly.reader import SessionReader
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.digest import EventDigest
from kohakuterrarium.session.store.events.former_names import (
    current_type,
    with_current_types,
)


def test_only_a_former_name_is_replaced():
    rows = [{"type": "note_changed", "a": 1}, {"type": "text"}, {}, "x", None]
    assert with_current_types(rows) == [
        {"type": "memory_changed", "a": 1},
        {"type": "text"},
        {},
        "x",
        None,
    ]
    assert current_type("note_seen") == "memory_seen"
    assert (current_type("tool_call"), current_type(None)) == ("tool_call", None)
    assert with_current_types([{"type": ["odd"]}]) == [{"type": ["odd"]}]


def test_the_digest_knows_both_names():
    digest = EventDigest()
    for seq, kind in enumerate(("note_changed", "text", "memory_changed", "note_seen")):
        digest.fold(seq, {"type": kind, "event_id": seq + 1})
    assert digest.memory_seqs() == [0, 2, 3]


@pytest.mark.parametrize("fresh", [True, False], ids=["reopened", "open"])
def test_every_way_to_read_a_file_gives_the_present_name(tmp_path, fresh):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.append_event("alice", "note_changed", {"note": "plan", "text": "x"})
    store.append_event("alice", "memory_seen", {"change_ids": ["n1"]})
    store.flush()
    if fresh:
        store.close()
        store = SessionStore(path)
    names = ["memory_changed", "memory_seen"]
    key = "alice:e000000"
    try:
        assert store.events.raw[key]["type"] == "note_changed", "the file stays"
        assert [e["type"] for e in store.get_events("alice")] == names
        assert [e["type"] for _, e in store.iter_events("alice", 0, 2)] == names
        assert [e["type"] for e in store.iter_events_reversed("alice")] == names[::-1]
        assert store.events[key]["type"] == store.events.get(key)["type"] == names[0]
        assert store.event_digest("alice").memory_seqs() == [0, 1]
    finally:
        store.close()
    with SessionReader(path) as reader:
        assert [e["type"] for e in reader.events("alice")] == names
