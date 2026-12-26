"""Unit tests for :mod:`kohakuterrarium.core.budget`."""

import pytest

from kohakuterrarium.core.budget import AlarmState, BudgetAxis, BudgetSet

SOFT, HARD, CRASH = AlarmState.SOFT, AlarmState.HARD, AlarmState.CRASH


@pytest.mark.parametrize(
    ("limits", "used", "alarms", "walled"),
    [
        ({"soft": 5, "hard": 10}, [5, 1], [SOFT], False),
        ({"soft": 5, "hard": 10}, [5, 5], [SOFT, HARD], True),
        # One step over several marks tells the last of them alone.
        ({"soft": 5, "hard": 10}, [16], [CRASH], True),
        # Without a hard limit the soft one comes back.
        ({"soft": 5}, [1] * 16, [SOFT] * 3, False),
        ({"hard": 10}, [5], [], False),
        ({"hard": 10}, [5, 5], [HARD], True),
    ],
)
def test_what_a_limit_tells_and_when_it_ends_the_work(limits, used, alarms, walled):
    budgets = BudgetSet(turn=BudgetAxis(name="turn", **limits))
    for amount in used:
        budgets.tick(turns=amount)
    assert budgets.drain_alarms() == [("turn", state) for state in alarms]
    assert budgets.drain_alarms() == []
    assert budgets.is_hard_walled() is walled


def test_the_limit_that_ended_the_work_is_named_before_one_that_only_reminds():
    budgets = BudgetSet(
        turn=BudgetAxis(name="turn", soft=3, hard=10),
        tool_call=BudgetAxis(name="tool_call", hard=2),
    )
    budgets.tick(turns=3, tool_calls=2)
    assert budgets.exhausted_axis() == "tool_call"
