"""``utils/timing/clock.py`` and its double ``testing/clock.py``."""

import asyncio
import time

import pytest

from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.utils.timing import clock as clock_module
from kohakuterrarium.utils.timing.clock import AwakeTime, Clock


async def test_the_real_clock_returns_at_the_time_or_at_a_change():
    clock, changed = Clock(), asyncio.Event()
    start = time.monotonic()
    await clock.wait_until(clock.now() + 0.05, changed)
    assert time.monotonic() - start >= 0.04
    asyncio.get_running_loop().call_later(0.02, changed.set)
    await asyncio.wait_for(clock.wait_until(clock.now() + 60, changed), 30)


async def test_the_real_clock_looks_again_after_the_computer_slept(monkeypatch):
    monkeypatch.setattr(clock_module, "LOOK_AGAIN_S", 0.02)
    clock = Clock()
    now, slept = clock.now(), [0]
    monkeypatch.setattr(clock, "now", lambda: now + slept[0])
    monkeypatch.setattr(clock_module, "elapsed", lambda: slept[0])
    waiting = asyncio.create_task(clock.wait_until(now + 3600, asyncio.Event()))
    await asyncio.sleep(0.05)
    assert not waiting.done()
    slept[0] = 7200
    await asyncio.wait_for(waiting, 30)


@pytest.mark.parametrize(("moved", "over"), [(-30 * 24 * 3600, True), (-5, False)])
async def test_a_wait_ends_when_the_clock_was_set_back(monkeypatch, moved, over):
    monkeypatch.setattr(clock_module, "LOOK_AGAIN_S", 0.02)
    clock, by = Clock(), [0]
    monkeypatch.setattr(clock, "now", lambda: time.time() + by[0])
    waiting = asyncio.create_task(clock.wait_until(clock.now() + 60, asyncio.Event()))
    await asyncio.sleep(0.05)
    by[0] = moved
    done, _ = await asyncio.wait({waiting}, timeout=5 if over else 0.2)
    assert bool(done) == over
    waiting.cancel()


async def test_a_sleep_counts_for_what_lasts_a_while(monkeypatch):
    monkeypatch.setattr(clock_module, "LOOK_AGAIN_S", 0.02)
    times = iter([0, 1, 7200])
    monkeypatch.setattr(clock_module, "elapsed", lambda: next(times))
    await asyncio.wait_for(Clock().wait(3600, asyncio.Event()), 30)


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


async def test_who_is_told_of_a_change_waits_no_more_before_it_has_gone_on():
    """Fault: a Gems asked to wake counted as waiting until its task ran, so a test took
    it for settled and read what it had said before."""
    clock, asked, never = FakeClock(0), asyncio.Event(), asyncio.Event()
    for name, changed in (("gem", asked), ("other", never)):
        asyncio.create_task(clock.wait(60, changed), name=name)
    await asyncio.sleep(0)
    assert clock.waiting == {"gem", "other"}
    asked.set()
    assert clock.waiting == {"other"}
    clock.sleep(60)
    assert clock.waiting == set()


async def test_a_wait_given_up_does_not_hold_the_fake_clock():
    """Fault: it went round for ever, and nothing else ran, when nobody had to settle."""
    clock, asked = FakeClock(0), []

    async def settled():
        asked.append(clock.now())
        assert len(asked) < 10, "the clock stands still"

    waiting = asyncio.create_task(clock.wait(5, asyncio.Event()))
    await asyncio.sleep(0)
    waiting.cancel()
    await clock.advance(20, settled)
    assert clock.now() == 20
