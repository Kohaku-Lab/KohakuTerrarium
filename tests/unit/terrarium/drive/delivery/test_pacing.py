"""How long a drive waits whose turns get nothing done, and what they used."""

from datetime import timedelta

import pytest

from kohakuterrarium.core.turn import Activity, TurnResult
from kohakuterrarium.terrarium.drive.delivery.pacing import work_of
from kohakuterrarium.terrarium.drive.goal import GoalDriveRegistration
from kohakuterrarium.terrarium.drive.models import DriveStatus
from kohakuterrarium.terrarium.drive.requests import DrivePatch
from tests.unit.terrarium.drive._harness import (
    USER,
    WORKER,
    build_manager,
    creature_request,
    make_snapshot,
)

IDLE = {"tool_calls": 0, "took_s": 2.0, "idle": True}
BUSY = {"tool_calls": 3, "took_s": 30.0, "idle": False}


def _turn(text="", *tools):
    calls = [Activity("tool_start", metadata={"tool_name": name}) for name in tools]
    return TurnResult("ok", text=text, activities=calls)


@pytest.mark.parametrize(
    ("turn", "calls", "idle"),
    [
        (_turn("Nothing to do."), 0, True),
        (_turn("Still waiting.", "drive_status", "group_drive"), 2, True),
        (_turn("Done.", "drive_status", "bash"), 2, False),
        (_turn("A long report. " * 100), 0, False),
        (None, 0, True),
    ],
)
def test_a_turn_is_idle_without_work_or_a_long_answer(turn, calls, idle):
    work = work_of(turn)
    assert (work["tool_calls"], work["idle"]) == (calls, idle)


async def _goal(**spec):
    h = build_manager(snapshot=make_snapshot(GoalDriveRegistration()))
    spec = {"objective": "watch", "autonomy": "continue_when_ready", **spec}
    record = await h.manager.create_drive(
        creature_request(kind="goal", spec=spec), actor=WORKER, graph_id="g1"
    )
    return h, record


async def _turns(h, detail) -> int:
    """Let every turn that is due now happen; each one ends with ``detail``."""
    h.sink.per_delivery_detail = _Always(detail)
    before = len(h.sink.delivered)
    for _ in range(3):
        await h.manager._scan_ready()
        await h.manager.dispatcher.dispatch_once()
        await h.manager.dispatcher.drain()
        h.clock.advance(1)
    return len(h.sink.delivered) - before


class _Always(dict):
    def __init__(self, detail):
        super().__init__()
        self.detail = detail

    def get(self, key, default=None):
        return self.detail


async def test_the_pause_doubles_up_to_an_hour_and_ends_with_work():
    h, record = await _goal()
    assert await _turns(h, IDLE) == 2
    waits = []
    for _ in range(8):
        waits.append((await h.manager.standing(record)).goes_on_at - h.clock())
        h.clock.advance(waits[-1].total_seconds())
        assert await _turns(h, IDLE) == 1
    minutes = [round(wait / timedelta(minutes=1)) for wait in waits]
    assert minutes == [1, 2, 4, 8, 16, 32, 60, 60]

    h.clock.advance(3600)
    assert await _turns(h, BUSY) == 3
    assert (await h.manager.standing(record)).goes_on_at is None


@pytest.mark.parametrize("by", ["another turn", "the user"])
async def test_something_new_ends_the_pause(by):
    h, record = await _goal()
    await _turns(h, IDLE)
    assert (await h.manager.standing(record)).goes_on_at
    if by == "another turn":
        h.manager.rouse("worker")
    else:
        paused = await h.manager.transition(
            record.drive_id,
            DriveStatus.PAUSED,
            expected_revision=record.revision,
            actor=USER,
            is_privileged=True,
        )
        await h.manager.transition(
            record.drive_id,
            DriveStatus.ACTIVE,
            expected_revision=paused.revision,
            actor=USER,
            is_privileged=True,
        )
    assert await _turns(h, IDLE) >= 1


@pytest.mark.parametrize(
    "budget", [{"max_turns": 2}, {"max_tool_calls": 6}, {"max_walltime_s": 60}]
)
async def test_every_budget_ends_the_turns(budget):
    h, _ = await _goal(budgets=budget)
    assert await _turns(h, BUSY) == 2
    assert await _turns(h, BUSY) == 0


async def test_a_change_while_a_turn_waits_does_not_end_the_turns():
    h, record = await _goal()
    await _turns(h, BUSY)
    await h.manager._scan_ready()
    await h.manager.update_drive(
        record.drive_id,
        DrivePatch(title="watch both"),
        expected_revision=record.revision,
        actor=USER,
        is_privileged=True,
    )
    assert await _turns(h, BUSY) >= 2
