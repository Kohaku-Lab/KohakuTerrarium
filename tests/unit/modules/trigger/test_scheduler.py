"""Unit tests for :mod:`kohakuterrarium.modules.trigger.scheduler`: the times it fires
at, also over a sleep, another time zone and a clock that is set.
"""

import asyncio
import os

from datetime import datetime

import pytest

from kohakuterrarium.core.events import EventType
from kohakuterrarium.modules.trigger.scheduler import SchedulerTrigger
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.utils.clock import follow_time_zone


async def _settled():
    for _ in range(12):
        await asyncio.sleep(0)


class _Watched:
    """A trigger on a clock of its own, and the local times it fired at."""

    def __init__(self, start, **schedule):
        self.clock = FakeClock(datetime.fromisoformat(start).timestamp())
        self.trigger = SchedulerTrigger(prompt="p", **schedule)
        self.trigger.clock = self.clock
        self.fired = []

    async def __aenter__(self):
        await self.trigger.start()
        self._task = asyncio.create_task(self._watch())
        await _settled()
        return self

    async def __aexit__(self, *_exc):
        await self.trigger.stop()
        await self._task

    async def _watch(self):
        while (event := await self.trigger.wait_for_trigger()) is not None:
            assert (event.type, event.content) == (EventType.TIMER, "p")
            self.fired.append(event.context["time"][5:16])

    async def wait(self, hours):
        await self.clock.advance(hours * 3600, _settled)
        await _settled()


@pytest.fixture
def summer_time():
    """A place where 02:00 to 03:00 is left out on 8 March and comes twice on 1 November."""
    with pytest.MonkeyPatch.context() as patch:
        # Windows does not read the rules, which are its own; Linux needs them.
        rules = "" if os.name == "nt" else ",M3.2.0,M11.1.0"
        patch.setenv("TZ", f"PST8PDT{rules}")
        follow_time_zone()
        days = [datetime(2026, 3, 7), datetime(2026, 3, 9), datetime(2026, 11, 2)]
        hours = [day.astimezone().utcoffset().total_seconds() / 3600 for day in days]
        if hours == [-8, -7, -8]:
            yield
    follow_time_zone()
    if hours != [-8, -7, -8]:
        pytest.skip("this system does not take a time zone from TZ")


@pytest.mark.parametrize(
    ("schedule", "start", "hours", "fired"),
    [
        ({"every_minutes": 30}, "2026-05-14T10:07", 1, ["05-14T10:30", "05-14T11:00"]),
        (
            {"every_minutes": 50},
            "2026-05-14T22:55",
            2,
            ["05-14T23:20", "05-15T00:00", "05-15T00:50"],
        ),
        (
            {"daily_at": "09:30"},
            "2026-05-14T08:00",
            26,
            ["05-14T09:30", "05-15T09:30"],
        ),
        ({"daily_at": "09:00"}, "2026-05-14T10:00", 24, ["05-15T09:00"]),
        ({"hourly_at": 45}, "2026-05-14T10:10", 1.7, ["05-14T10:45", "05-14T11:45"]),
        ({"hourly_at": 30}, "2026-05-14T10:50", 1, ["05-14T11:30"]),
        ({}, "2026-05-14T10:00", 0.02, ["05-14T10:01"]),
        # 14 May 2026 is a Thursday.
        (
            {"daily_at": "09:00", "days": ["mon", "thu"]},
            "2026-05-14T08:00",
            8 * 24,
            ["05-14T09:00", "05-18T09:00", "05-21T09:00"],
        ),
        (
            {"daily_at": "09:00", "days": [5, "last"]},
            "2026-01-30T10:00",
            40 * 24,
            ["01-31T09:00", "02-05T09:00", "02-28T09:00", "03-05T09:00"],
        ),
        # Two days that a month lacks are one last day.
        (
            {"daily_at": "09:00", "days": [30, 31]},
            "2026-02-01T10:00",
            60 * 24,
            ["02-28T09:00", "03-30T09:00", "03-31T09:00"],
        ),
        (
            {"every_minutes": 720, "days": ["sat"]},
            "2026-05-14T10:00",
            4 * 24,
            ["05-16T00:00", "05-16T12:00"],
        ),
        (
            {"hourly_at": 59, "days": [16]},
            "2026-05-15T22:30",
            2.6,
            ["05-16T00:59"],
        ),
    ],
)
async def test_the_times_of_a_schedule(schedule, start, hours, fired):
    async with _Watched(start, **schedule) as one:
        await one.wait(hours)
        assert one.fired == fired


@pytest.mark.parametrize(
    ("schedule", "start", "hours", "fired"),
    [
        # 23 and 25 hours lie between these two.
        (
            {"daily_at": "09:00"},
            "2026-03-07T08:30",
            24,
            ["03-07T09:00", "03-08T09:00"],
        ),
        (
            {"daily_at": "09:00"},
            "2026-10-31T08:30",
            25.6,
            ["10-31T09:00", "11-01T09:00"],
        ),
        # A time that is left out comes as soon as it is over.
        ({"daily_at": "02:30"}, "2026-03-08T00:00", 5, ["03-08T03:30"]),
        # The hour that comes twice has its times twice.
        (
            {"hourly_at": 30},
            "2026-11-01T00:40",
            3,
            ["11-01T01:30", "11-01T01:30", "11-01T02:30"],
        ),
        (
            {"every_minutes": 60},
            "2026-03-08T00:30",
            3,
            ["03-08T01:00", "03-08T03:00", "03-08T04:00"],
        ),
    ],
)
async def test_a_day_of_another_length(summer_time, schedule, start, hours, fired):
    async with _Watched(start, **schedule) as one:
        await one.wait(hours)
        assert one.fired == fired


@pytest.mark.parametrize("when", [{"every_minutes": 30}, {"hourly_at": 0}])
def test_the_next_time_is_a_whole_minute(when):
    start = datetime(2026, 5, 14, 9, 46).timestamp()
    for step in range(500):
        trigger = SchedulerTrigger(**when)
        trigger.clock = FakeClock(start + step * 0.123457)
        assert trigger.next_at() == datetime(2026, 5, 14, 10).timestamp()


async def test_the_next_time_is_told_before_it_starts_and_while_it_runs():
    def told(trigger):
        return datetime.fromtimestamp(trigger.next_at()).isoformat()[5:16]

    watched = _Watched("2026-05-14T10:00", daily_at="09:00", days=["mon", "last"])
    assert told(watched.trigger) == "05-18T09:00"
    async with watched as one:
        await one.wait(5 * 24)
        assert (one.fired, told(one.trigger)) == (["05-18T09:00"], "05-25T09:00")
        await one.wait(7 * 24)
        assert told(one.trigger) == "05-31T09:00"


async def test_a_certain_day_that_was_slept_through_comes_once_at_waking():
    async with _Watched("2026-05-14T08:00", daily_at="09:00", days=["fri"]) as one:
        one.clock.sleep(3 * 24 * 3600)
        await _settled()
        assert one.fired == ["05-17T08:00"]
        await one.wait(6 * 24)
        assert one.fired == ["05-17T08:00", "05-22T09:00"]


async def test_a_time_that_was_slept_through_comes_once_at_waking():
    async with _Watched("2026-05-14T08:00", daily_at="09:00") as one:
        one.clock.sleep(3 * 24 * 3600 + 7200)
        await _settled()
        assert one.fired == ["05-17T10:00"]
        await one.wait(23)
        assert one.fired == ["05-17T10:00", "05-18T09:00"]


@pytest.mark.parametrize(
    ("schedule", "set_to", "fired"),
    [
        ({"daily_at": "09:00"}, "2026-05-14T08:30", ["05-14T09:00", "05-15T09:00"]),
        ({"daily_at": "09:00"}, "2026-05-15T08:30", ["05-14T09:00", "05-15T09:00"]),
        # The clock was a month ahead.
        ({"daily_at": "09:00"}, "2026-04-14T08:30", ["05-14T09:00", "04-14T09:00"]),
        ({"hourly_at": 0}, "2026-05-14T08:30", ["05-14T09:00", "05-14T09:00"]),
    ],
)
async def test_a_clock_that_is_set_while_it_waits(schedule, set_to, fired):
    async with _Watched("2026-05-14T08:59", **schedule) as one:
        await one.wait(0.1)
        one.clock.set(datetime.fromisoformat(set_to).timestamp())
        await one.wait(0.6 if fired[1][:5] == set_to[5:10] else 24.6)
        assert one.fired == fired


async def test_stopped_or_never_started_it_does_not_fire():
    trigger = SchedulerTrigger(prompt="p")
    assert await trigger.wait_for_trigger() is None
    async with _Watched("2026-05-14T08:00", daily_at="09:00") as one:
        pass
    assert one.fired == []


class TestResume:
    def test_resume_dict_round_trip(self):
        original = SchedulerTrigger(every_minutes=15, prompt="p", days="Monday, 5")
        clone = SchedulerTrigger.from_resume_dict(original.to_resume_dict())
        assert clone.every_minutes == 15
        assert clone.days == ["mon", 5]
        assert clone.prompt == "p"
        assert clone.daily_at is None
