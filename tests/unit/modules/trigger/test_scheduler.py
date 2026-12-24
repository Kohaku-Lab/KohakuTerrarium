"""How long a schedule waits, and that it fires then."""

import asyncio
from datetime import datetime

import pytest

from kohakuterrarium.modules.trigger import scheduler
from kohakuterrarium.modules.trigger.scheduler import SchedulerTrigger


@pytest.mark.parametrize(
    "schedule, now, minutes",
    [
        ({"every_minutes": 30}, (10, 7), 23),
        ({"every_minutes": 30}, (10, 30), 30),
        ({"every_minutes": 30}, (23, 50), 10),
        ({"daily_at": "09:30"}, (8, 0), 90),
        ({"daily_at": "09:00"}, (10, 0), 23 * 60),
        ({"hourly_at": 45}, (10, 10), 35),
        ({"hourly_at": 30}, (10, 50), 40),
        ({"hourly_at": 0}, (10, 50), 10),
        ({}, (10, 0), 1),
    ],
)
async def test_a_schedule_fires_at_the_next_time_of_the_clock(
    monkeypatch, schedule, now, minutes
):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 5, 14, *now)

    waited = []

    async def wait_for(waiter, timeout):
        waiter.close()
        waited.append(timeout)
        raise asyncio.TimeoutError

    monkeypatch.setattr(scheduler, "datetime", Clock)
    monkeypatch.setattr(scheduler.asyncio, "wait_for", wait_for)
    trigger = SchedulerTrigger(prompt="scheduled", **schedule)
    await trigger.start()
    event = await trigger.wait_for_trigger()
    assert waited == [minutes * 60]
    assert (event.type, event.content) == ("timer", "scheduled")
