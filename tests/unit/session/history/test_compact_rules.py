"""Which events a summary stands for when a later turn does not say its branch."""

import pytest

from kohakuterrarium.session.history import replay


def _asked(event_id, turn, branch):
    return {
        "event_id": event_id,
        "type": "user_message",
        "content": f"{turn}.{branch}",
        "turn_index": turn,
        "branch_id": branch,
    }


def _summary(event_id, text, path):
    return {
        "event_id": event_id,
        "type": "compact_replace",
        "summary": text,
        "replaced_from_event_id": 1,
        "replaced_to_event_id": 3,
        "compact_path": path,
    }


@pytest.mark.parametrize(
    "view, expected, covered",
    [({1: 1}, "of the first", {1}), ({1: 2}, "of the second", {2, 3})],
)
def test_a_summary_stands_for_its_own_branch_alone(view, expected, covered):
    events = [
        _asked(1, 1, 1),
        _asked(2, 1, 2),
        # It went on from the version that was the newest then.
        _asked(3, 2, 1),
        _summary(4, "of the first", [[1, 1]]),
        _summary(5, "of the second", [[1, 2], [2, 1]]),
    ]
    rules = replay.compact_replacement_rules(events, view)
    assert [rule.summary for rule in rules] == [expected]
    assert replay.compact_covered_event_ids(events, view) == covered
