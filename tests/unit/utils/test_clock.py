"""``utils/clock.py`` and its double ``testing/clock.py``."""

import asyncio
import time

from kohakuterrarium.utils import clock as clock_module
from kohakuterrarium.utils.clock import AwakeTime, Clock
from kohakuterrarium.testing.clock import FakeClock


async def test_the_real_clock_returns_at_the_time_or_at_a_change():
    clock, changed = Clock(), asyncio.Event()
    start = time.monotonic()
    await clock.wait_until(clock.now() + 0.05, changed)
    assert time.monotonic() - start >= 0.04
    asyncio.get_running_loop().call_later(0.02, changed.set)
    await asyncio.wait_for(clock.wait_until(clock.now() + 60, changed), 5)


async def test_the_real_clock_looks_again_after_the_computer_slept(monkeypatch):
    monkeypatch.setattr(clock_module, "LOOK_AGAIN_S", 0.02)
    clock = Clock()
    now = time.time()
    times = iter([now, now, now + 7200])
    monkeypatch.setattr(clock, "now", lambda: next(times))
    await asyncio.wait_for(clock.wait_until(now + 3600, asyncio.Event()), 5)


async def test_a_sleep_counts_for_what_lasts_a_while(monkeypatch):
    monkeypatch.setattr(clock_module, "LOOK_AGAIN_S", 0.02)
    times = iter([0, 1, 7200])
    monkeypatch.setattr(clock_module, "elapsed", lambda: next(times))
    await asyncio.wait_for(Clock().wait(3600, asyncio.Event()), 5)


def test_a_time_in_which_nobody_looked_is_left_out():
    now = [100.0]
    awake = AwakeTime(lambda: now[0])
    began = awake()
    now[0] += 4
    assert awake() - began == 4 and awake.stood_still() == 0
    now[0] += 3 * 3600
    assert awake() - began < 10
    assert 3 * 3600 - 10 < awake.stood_still() <= 3 * 3600


async def test_the_fake_clock_stops_at_every_time_somebody_waits_for():
    clock, seen = FakeClock(100), []

    async def tick():
        while clock.now() < 130:
            await clock.wait_until(clock.now() + 10, asyncio.Event())
            seen.append(clock.now())

    async def settled():
        for _ in range(10):
            await asyncio.sleep(0)

    task = asyncio.create_task(tick())
    await clock.advance(25, settled)
    assert (seen, clock.now(), clock.waiters) == ([110, 120], 125, 1)
    await clock.advance(5, settled)
    assert seen == [110, 120, 130]
    await task
