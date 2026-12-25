"""What counts as a failure, a compaction or a tool call of a turn."""

import pytest

from kohakuterrarium.session.store.events.tally import Did, TurnTally, event_failed

CALL = {"type": "tool_call", "turn_index": 1}
RESULT = {"type": "tool_result", "turn_index": 1}
FAILED = Did.RECORDED | Did.FAILED | Did.ANY_FAILED
COMPACTED = Did.RECORDED | Did.COMPACTED | Did.ANY_COMPACTED


@pytest.mark.parametrize(
    ("fields", "failed"),
    [
        ({}, False),
        ({"exit_code": 0}, False),
        ({"exit_code": None, "error": ""}, False),
        ({"exit_code": 2}, True),
        ({"exit_code": "1"}, True),
        ({"error": "boom"}, True),
        ({"success": False}, True),
        ({"interrupted": True}, True),
        ({"final_state": "Cancelled"}, True),
        ({"type": "tool_error"}, True),
        ({"type": "text", "exit_code": 1}, False),
    ],
)
def test_a_failed_event(fields, failed):
    assert event_failed({**RESULT, **fields}) is failed


@pytest.mark.parametrize(
    ("events", "calls", "turns"),
    [
        # The same row stored twice is one call of its turn.
        ([CALL, CALL], 2, {1: (Did.RECORDED, 1)}),
        ([CALL, {**CALL, "call_id": "b"}], 2, {1: (Did.RECORDED, 2)}),
        # What a new branch repeats did not happen again.
        ([CALL, {**CALL, "carried": True}], 1, {1: (Did.RECORDED, 1)}),
        ([{**RESULT, "error": "x"}], 0, {1: (FAILED, 0)}),
        ([{"type": "compact_replace", "spawned_in_turn": 2}], 0, {2: (COMPACTED, 0)}),
        # Outside the numbered turns only the diagnostics see it.
        ([{"type": "tool_error", "turn_index": 0}], 0, {0: (Did.ANY_FAILED, 0)}),
        ([{"type": "tool_error"}], 0, {}),
        # A failed model call is a diagnostic, not a failure of the turn's work.
        (
            [{"type": "token_usage", "turn_index": 3, "success": False}],
            0,
            {3: (Did.RECORDED | Did.ANY_FAILED, 0)},
        ),
    ],
)
def test_what_a_turn_did(events, calls, turns):
    tally = TurnTally.of(events)
    assert tally.calls == calls
    assert {turn: tuple(row[:2]) for turn, row in tally.turns.items()} == turns


def test_a_plugin_at_work_later_does_not_make_a_turn_longer():
    late = {"type": "plugin_hook_timing", "turn_index": 1, "ts": 900.0}
    tally = TurnTally.of([{**CALL, "ts": 10.0}, {**RESULT, "ts": 12.0}, late])
    assert tally.turns[1][2:] == [10.0, 12.0]
