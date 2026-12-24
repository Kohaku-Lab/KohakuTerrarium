"""Unit tests for :mod:`kohakuterrarium.core.budget`."""

import pytest

from kohakuterrarium.core.budget import (
    AlarmState,
    BudgetAxis,
    BudgetExhausted,
    BudgetSet,
    IterationBudget,
)

# ── BudgetAxis ───────────────────────────────────────────────────────


class TestBudgetAxisAlarms:

    def test_soft_alarm_fires_exactly_once(self):
        a = BudgetAxis(name="x", soft=5, hard=10)
        a.consume(5)
        assert a.last_alarm is AlarmState.SOFT
        assert a.pending_transitions == [AlarmState.SOFT]
        # Re-cross the soft threshold — no new transition.
        a.consume(1)
        assert a.pending_transitions == [AlarmState.SOFT]

    def test_without_a_hard_limit_the_soft_alarm_repeats(self):
        a = BudgetAxis(name="x", soft=5)
        for _ in range(16):
            a.consume()
        assert a.pending_transitions == [AlarmState.SOFT] * 3
        assert a.last_alarm is AlarmState.SOFT

    def test_hard_alarm_supersedes_soft(self):
        a = BudgetAxis(name="x", soft=5, hard=10)
        a.consume(5)
        a.consume(5)  # reaches hard
        assert a.last_alarm is AlarmState.HARD
        assert a.pending_transitions == [AlarmState.SOFT, AlarmState.HARD]

    def test_crash_supersedes_hard(self):
        a = BudgetAxis(name="x", soft=5, hard=10)
        a.consume(16)  # 16 >= 15 (1.5x hard) → CRASH
        assert a.last_alarm is AlarmState.CRASH
        # Just CRASH (the chain skips intermediate alarms when one
        # tick crosses multiple thresholds).
        assert a.pending_transitions == [AlarmState.CRASH]

    def test_soft_threshold_zero_disables_soft(self):
        a = BudgetAxis(name="x", soft=0, hard=10)
        a.consume(5)
        # No soft alarm because soft=0.
        assert a.last_alarm is AlarmState.OK
        a.consume(5)
        assert a.last_alarm is AlarmState.HARD


# ── BudgetSet ────────────────────────────────────────────────────────


def _set_all(*, turn_hard=10, walltime_hard=60, tool_hard=5) -> BudgetSet:
    return BudgetSet(
        turn=BudgetAxis(name="turn", hard=turn_hard),
        walltime=BudgetAxis(name="walltime", hard=walltime_hard),
        tool_call=BudgetAxis(name="tool_call", hard=tool_hard),
    )


class TestBudgetSet:

    def test_tick_ignores_disabled_axes(self):
        s = BudgetSet(turn=BudgetAxis(name="turn", hard=10))
        s.tick(turns=1, seconds=5, tool_calls=3)
        assert s.turn.used == 1
        # No walltime/tool_call axes to consume — must not crash.

    def test_drain_alarms_returns_and_clears(self):
        s = _set_all(turn_hard=2, tool_hard=1)
        s.tick(turns=2)  # hard on turn
        s.tick(tool_calls=1)  # hard on tool_call
        alarms = s.drain_alarms()
        names = [name for name, _ in alarms]
        assert "turn" in names
        assert "tool_call" in names
        # Second drain — empty (cleared after first).
        assert s.drain_alarms() == []

    def test_is_crashed_when_over_1_5x(self):
        s = _set_all(turn_hard=2)
        s.tick(turns=3)  # 3 >= 1.5*2
        assert s.is_crashed() is True
        # Hard-walled is also True (CRASH ⊃ HARD severity).
        assert s.is_hard_walled() is True

    def test_exhausted_axis_returns_highest_severity(self):
        s = _set_all(turn_hard=10, tool_hard=2)
        # Turn hits soft only (no soft set → no soft alarm), tool hits hard.
        s.turn.soft = 3
        s.tick(turns=3)  # soft on turn
        s.tick(tool_calls=2)  # hard on tool_call
        # ``hard`` outranks ``soft``.
        assert s.exhausted_axis() == "tool_call"


# ── IterationBudget ──────────────────────────────────────────────────


class TestIterationBudget:

    def test_explicit_total(self):
        ib = IterationBudget(remaining=2, total=10)
        assert ib.total == 10
        # ``used`` derived from total - remaining = 8.
        assert ib.budgets.turn.used == 8

    def test_consume_over_raises(self):
        ib = IterationBudget(remaining=1)
        with pytest.raises(BudgetExhausted, match="exhausted"):
            ib.consume(2)
