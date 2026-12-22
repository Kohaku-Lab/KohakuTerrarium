"""Unit tests for :mod:`kohakuterrarium.terrarium.session.event_ids`."""

from kohakuterrarium.terrarium.session.event_ids import (
    EventIdMap,
    remap_messages,
    remap_references,
    remap_state,
)


def _ids(*pairs):
    ids = EventIdMap()
    for source, destination in pairs:
        ids.add(source, destination)
    return ids


class TestEventIdMap:
    def test_span_uses_only_copied_events_between_the_bounds(self):
        # 3 and 6 belong to another agent of the same session.
        ids = _ids((2, 10), (4, 11), (5, 14), (9, 15))
        assert ids.span(1, 3) == (10, 10)
        assert ids.span(3, 6) == (11, 14)
        assert ids.span(6, 8) is None

    def test_span_and_through_of_a_log_that_is_not_in_id_order(self):
        ids = _ids((5, 20), (2, 21), (8, 7))
        assert ids.span(2, 5) == (20, 21)
        assert ids.span(2, 8) == (7, 21)
        assert ids.through(4) == 21

    def test_through_is_the_newest_copied_event_at_or_below(self):
        ids = _ids((2, 10), (4, 11))
        assert [ids.through(n) for n in (0, 1, 2, 3, 4, 99)] == [0, 0, 10, 10, 11, 11]
        assert EventIdMap().through(5) == 0

    def test_exact_ignores_values_that_are_not_event_ids(self):
        ids = _ids((1, 7), (None, 8), (True, 9))
        assert (ids.exact(1), ids.exact(2), ids.exact(True)) == (7, None, None)
        assert len(ids) == 1


class TestRemapReferences:
    def test_range_without_copied_events_covers_nothing(self):
        record = {"replaced_from_event_id": 6, "replaced_to_event_id": 8}
        assert remap_references(record, _ids((2, 10), (9, 15))) == {
            "replaced_from_event_id": 0,
            "replaced_to_event_id": 0,
        }

    def test_unknown_range_stays_unknown(self):
        record = {"replaced_from_event_id": None, "replaced_to_event_id": None}
        assert remap_references(record, _ids((1, 2))) == record

    def test_references_to_events_that_were_not_copied_are_dropped(self):
        record = {"compact_result_event_ids": [4, 2, 3], "result_event_id": 3}
        assert remap_references(record, _ids((2, 10), (4, 11))) == {
            "compact_result_event_ids": [10, 11]
        }
        assert record["result_event_id"] == 3

    def test_messages_keep_everything_but_the_translated_metadata(self):
        messages = [
            {"role": "user", "content": "hi"},
            {"role": "tool", "metadata": {"result_event_id": 2, "job_id": "j"}},
        ]
        assert remap_messages(messages, _ids((2, 10))) == [
            {"role": "user", "content": "hi"},
            {"role": "tool", "metadata": {"result_event_id": 10, "job_id": "j"}},
        ]
        assert remap_messages(None, _ids()) is None


class TestRemapState:
    def test_watermarks_and_cutoffs_follow_the_log(self):
        ids = _ids((2, 10), (4, 11))
        assert remap_state("snapshot_event_id", 3, ids) == 10
        assert remap_state("snapshot_branch", {"context_cutoff_event_id": 4}, ids) == {
            "context_cutoff_event_id": 11
        }
        record = {
            "watermark": 9,
            "context_cutoff_event_id": 0,
            "messages": [
                {"role": "user", "metadata": {"compact_result_event_ids": [4]}}
            ],
        }
        assert remap_state("branch_snapshots", [record], ids) == [
            {
                "watermark": 11,
                "context_cutoff_event_id": 0,
                "messages": [
                    {"role": "user", "metadata": {"compact_result_event_ids": [11]}}
                ],
            }
        ]

    def test_other_state_is_unchanged(self):
        assert remap_state("turn_count", 4, _ids((4, 11))) == 4
