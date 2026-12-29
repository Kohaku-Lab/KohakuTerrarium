"""Events read by their place in the log of an agent."""

import pytest

from kohakuterrarium.session.store.events.seq_index import (
    EventSeqIndex,
    event_seq,
    rows_from,
)


@pytest.mark.parametrize(
    ("key", "seq"),
    [
        ("a:e000012", 12),
        (b"a:e1000000", 1000000),
        ("a:e2e:e000001", None),
        ("b:e000001", None),
        ("a:e", None),
    ],
)
def test_event_seq_reads_only_the_agents_own_numeric_keys(key, seq):
    assert event_seq(key, "a") == seq


def _contents(events):
    return [event["content"] for event in events]


def test_rows_are_numeric_past_the_padding_width(store):
    seqs = [999998, 999999, 1000000, 1000001]
    for seq in seqs:
        store.events[f"a:e{seq:06d}"] = {"event_id": seq}
    assert store.event_seqs("a", 0, 2000000) == seqs
    assert store.event_seqs("a", 999999, 1000001) == seqs[1:3]
    assert store.event_keys("a", 1, 3) == ["a:e999999", "a:e1000000"]
    assert store.event_count("a") == 4
    assert EventSeqIndex().count_below(store.events, "a", 1000000) == 2


@pytest.mark.parametrize("million", [[], [1000000, 1000001, 1234567, 2000000]])
def test_the_end_of_a_log_is_listed_whole(store, million):
    """From any place in it, also where the numbers get another digit."""
    seqs = [0, 1, 8, 9, 10, 99, 100, 12345, 99999, 100000, 199999, 999999, *million]
    for seq in seqs:
        store.events[f"a:e{seq:06d}"] = store.events[f"a:b:e{seq:06d}"] = {}
    for start in {*seqs, *(seq + 1 for seq in seqs)}:
        found = [seq for seq, _ in rows_from(store.events, "a", start)]
        assert found == [seq for seq in seqs if seq >= start], start


def test_appends_reach_a_built_index_without_a_rescan(store, watch):
    for name in ("a", "a:b", "a"):
        store.append_event(name, "text", {"content": "x"})
    assert (store.event_count("a"), store.event_count("a:b")) == (2, 1)
    table = watch(store)
    for name in ("a", "a:b", "a"):
        store.append_event(name, "text", {"content": "x"})
    assert store.event_keys("a", 1, 99) == ["a:e000001", "a:e000002", "a:e000003"]
    assert (store.event_count("a"), store.event_count("a:b")) == (4, 2)
    assert table.scans == 0
    assert store.event_count("nobody") == 0 and store.event_keys("nobody", 0, 5) == []


def test_a_key_recorded_out_of_order_stands_in_its_place(store):
    index = EventSeqIndex()

    def seqs():
        return [seq for seq, _ in index.rows(store.events, "a")]

    assert seqs() == []
    for seq in (5, 2, 2, 9):
        index.record("a", f"a:e{seq:06d}", seq)
    assert seqs() == [2, 5, 9]
    index.clear()
    assert seqs() == []


def test_sequence_reads_return_the_requested_slices(store):
    for n in range(40):
        store.append_event("a", "text", {"content": f"c{n}"})
    assert _contents(store.get_events_from_seq("a", 37)) == ["c37", "c38", "c39"]
    assert _contents(store.get_events_in_seq_range("a", 3, 5)) == ["c3", "c4"]
    found = store.get_events_at_seqs("a", [9, 1, 99])
    assert {seq: e["content"] for seq, e in found.items()} == {1: "c1", 9: "c9"}
    assert store.get_events_at_seqs("a", []) == {}
    assert _contents(store.iter_events_reversed("a")) == [
        f"c{n}" for n in reversed(range(40))
    ]


def test_reversed_read_stops_without_decoding_the_whole_log(store, watch):
    for n in range(200):
        store.append_event("a", "text", {"content": f"c{n}"})
    decoded = []
    watch(store).before_read = decoded.extend
    assert next(store.iter_events_reversed("a"))["content"] == "c199"
    assert len(decoded) <= 16
