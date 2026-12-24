"""Tokens, cost and failures per turn: nothing twice, nothing left out."""

from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.tally import TurnTally
from kohakuterrarium.studio.persistence.viewer.rollups import (
    Usage,
    aggregate_turn_rollups,
    creature_total_usage,
    rollups_or_derived,
    turn_rows,
)


def _event(kind, tokens=None, turn=1, **more):
    used = tokens and {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]}
    return {
        "type": kind,
        **({"turn_index": turn} if turn else {}),
        **(used or {}),
        **more,
    }


def _sub(tokens=None, turn=1, kind="subagent_result", **more):
    return _event(kind, tokens, turn, name="explore", job_id="j1", **more)


def _rows(events):
    return turn_rows("alice", Usage(events, TurnTally.of(events)), [])


@pytest.mark.parametrize(
    "events, tokens, failed",
    [
        ([_event("token_usage", (5, 2))], (5, 2), False),
        ([_event("tool_result", error="boom", exit_code=1)], (0, 0), True),
        ([_event("turn_token_usage", (10, 4)), _sub((5, 2))], (15, 6), False),
        # A sub-agent alone makes the row of its turn.
        ([_sub((9, 1))], (9, 1), False),
        # What it reports while it runs and at its end is one use.
        ([_sub((6, 2), kind="subagent_token_usage"), _sub((6, 2))], (6, 2), False),
        ([_event("turn_token_usage", (1, 1)), _sub((1, 0), error="x")], (2, 1), True),
        ([_event("turn_token_usage", (1, 1)), _sub(error="x")], (1, 1), True),
    ],
)
def test_the_row_of_a_turn(events, tokens, failed):
    [row] = _rows(events)
    assert (row["tokens_in"], row["tokens_out"]) == tokens
    assert bool(row["has_error"]) is failed


def test_a_turn_begins_with_the_first_of_its_sub_agents():
    events = [_event("turn_token_usage", (1, 1), ts=100.0), _sub((2, 1), ts=50.0)]
    [row] = _rows(events)
    assert row["started_at"] == 50.0
    assert [s["subagent_name"] for s in row["subagent_breakdown"]] == ["explore"]


def test_a_saved_row_counts_and_the_events_say_whether_it_failed(tmp_path):
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        store.init_meta("sess", "agent", "/p", "/w", ["alice"])
        saved = {"tokens_in": 100, "tokens_out": 50, "cost_usd": 0.42}
        store.save_turn_rollup("alice", 1, saved)
        store.append_event("alice", "tool_error", {"error": "boom"}, turn_index=1)
        store.append_event("alice", "compact_complete", {}, turn_index=1)
        store.flush()
        [row] = rollups_or_derived(store, "alice")
        [turn] = aggregate_turn_rollups(store)
    for one in (row, turn):
        assert {key: one[key] for key in saved} == saved
        assert (one["has_error"], one["compacted"]) == (True, True)


@pytest.mark.parametrize(
    "events, tokens",
    [
        (
            [_event("turn_token_usage", (100, 40), turn) for turn in (1, None)],
            (200, 80),
        ),
        # The sum of a turn counts in place of its calls.
        (
            [
                _event("token_usage", (30, 10)),
                _event("turn_token_usage", (30, 10)),
                _event("token_usage", (20, 5), turn=None),
            ],
            (50, 15),
        ),
        # One job whose end belongs to no turn.
        (
            [
                _sub((30, 20), kind="subagent_token_usage", total_tokens=50),
                _sub((48, 32), turn=None, total_tokens=80),
            ],
            (48, 32),
        ),
    ],
)
def test_the_sum_of_a_creature(events, tokens):
    used = creature_total_usage(events, [])
    assert (used["tokens_in"], used["tokens_out"]) == tokens


def test_the_cost_of_a_creature_and_its_sub_agents_add_up():
    events = [_sub((10, 0), cost_usd=0.02)]
    used = creature_total_usage(events, [{"turn_index": 1, "cost_usd": 0.05}])
    assert used["cost_usd"] == 0.07


def test_what_a_new_branch_repeats_is_counted_once():
    rows = [
        _event("tool_call", call_id="one", ts=1.0),
        _sub(error="x", tokens_in=5, ts=2.0),
    ]
    again = [{**row, "carried": True, "ts": 3.0} for row in rows]
    again[1].pop("tokens_in")
    once = _rows(rows)
    assert _rows([*rows, *again]) == once
    assert (once[0]["tool_calls"], once[0]["tokens_in"]) == (1, 5)
    assert len(once[0]["subagent_breakdown"]) == 1
