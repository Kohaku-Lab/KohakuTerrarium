"""``studio/manage/watch/clock.py`` and its double ``testing/clock.py``."""

import asyncio
import time

from kohakuterrarium.studio.manage.watch import clock as clock_module
from kohakuterrarium.studio.manage.watch.clock import Clock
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
