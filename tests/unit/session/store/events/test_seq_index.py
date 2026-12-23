"""Sequence-ordered event key index against real native session tables."""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.seq_index import EventSeqIndex, event_seq


def test_event_seq_reads_only_the_agents_own_numeric_keys():
    assert event_seq("a:e000012", "a") == 12
    assert event_seq(b"a:e1000000", "a") == 1000000
    # A longer namespace sharing the prefix is not this agent's key.
    assert event_seq("a:e2e:e000001", "a") is None
    assert event_seq("b:e000001", "a") is None
    assert event_seq("a:e", "a") is None


def test_rows_are_numeric_past_the_padding_width(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        for seq in (999998, 999999, 1000000, 1000001):
            store.events[f"a:e{seq:06d}"] = {"event_id": seq}
        store.events.flush_cache()
        index = EventSeqIndex()
        assert [seq for seq, _ in index.rows(store.events, "a")] == [
            999998,
            999999,
            1000000,
            1000001,
        ]
        assert index.rows(store.events, "a", 999999, 1000001) == [
            (999999, "a:e999999"),
            (1000000, "a:e1000000"),
        ]
        assert index.count(store.events, "a") == 4
        assert index.count_below(store.events, "a", 1000000) == 2
    finally:
        store.close()


def test_appends_reach_a_built_index_without_a_rescan(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        store.append_event("a", "text", {"content": "one"})
        assert store._seq_index.count(store.events, "a") == 1
        scans = []
        real_keys = store.events.keys

        class Counting:
            def __getattr__(self, name):
                return getattr(store.events, name)

            def keys(self, *args, **kwargs):
                scans.append(1)
                return real_keys(*args, **kwargs)

        store.append_event("a", "text", {"content": "two"})
        store.append_event("b", "text", {"content": "other agent"})
        assert store._seq_index.rows(Counting(), "a") == [
            (0, "a:e000000"),
            (1, "a:e000001"),
        ]
        assert scans == []
    finally:
        store.close()


def test_discard_and_out_of_order_record_keep_the_order(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        index = EventSeqIndex()
        assert index.rows(store.events, "a") == []
        index.record("a", "a:e000005", 5)
        index.record("a", "a:e000002", 2)
        index.record("a", "a:e000002", 2)
        index.record("a", "a:e000009", 9)
        assert [seq for seq, _ in index.rows(store.events, "a")] == [2, 5, 9]
        index.discard("a", 5)
        index.discard("a", 7)
        assert [seq for seq, _ in index.rows(store.events, "a")] == [2, 9]
        index.clear()
        assert index.rows(store.events, "a") == []
    finally:
        store.close()


def test_sequence_reads_return_the_requested_slices(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        for n in range(40):
            store.append_event("a", "text", {"content": f"c{n}"})
        assert [e["content"] for e in store.get_events_from_seq("a", 37)] == [
            "c37",
            "c38",
            "c39",
        ]
        assert [e["content"] for e in store.get_events_in_seq_range("a", 3, 5)] == [
            "c3",
            "c4",
        ]
        assert {
            s: e["content"]
            for s, e in store.get_events_at_seqs("a", [9, 1, 99]).items()
        } == {
            1: "c1",
            9: "c9",
        }
        assert store.get_events_at_seqs("a", []) == {}
        newest_first = store.iter_events_reversed("a")
        assert [next(newest_first)["content"] for _ in range(3)] == [
            "c39",
            "c38",
            "c37",
        ]
        assert [e["content"] for e in store.iter_events_reversed("a")] == [
            f"c{n}" for n in reversed(range(40))
        ]
    finally:
        store.close()


def test_reversed_read_stops_without_decoding_the_whole_log(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        for n in range(500):
            store.append_event("a", "text", {"content": f"c{n}"})
        store._flush_events_cache()
        decoded = []
        table = store.events

        class Counting:
            def __getattr__(self, name):
                return getattr(table, name)

            def get_many(self, keys, default=None):
                decoded.append(len(keys))
                return table.get_many(keys, default)

        store.events = Counting()
        try:
            assert next(store.iter_events_reversed("a"))["content"] == "c499"
        finally:
            store.events = table
        assert sum(decoded) <= 16
    finally:
        store.close()


def test_events_are_counted_and_named_by_position(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        assert store.event_count("a") == 0 and store.event_keys("a", 0, 5) == []
        for name in ("a", "a:b", "a", "a"):
            store.append_event(name, "text", {"content": "x"})
        assert store.event_count("a") == 3 and store.event_count("a:b") == 1
        keys = [key.decode() for key, _ in store._event_rows("a")]
        assert store.event_keys("a", 1, 3) == keys[1:3]
        assert store.event_keys("a", 2, 99) == keys[2:]
    finally:
        store.close(update_status=False)
