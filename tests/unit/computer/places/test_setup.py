"""Setting up: one at a time, its stage while it runs, its failure afterwards."""

import asyncio

import pytest

from kohakuterrarium.computer.places.setup import SetUp


async def test_two_callers_wait_for_the_same_work_and_may_leave():
    going, done = asyncio.Event(), []
    set_up, stages = SetUp(), []

    async def work(report):
        report("first")
        await going.wait()
        done.append(1)

    callers = [asyncio.create_task(set_up.run(work, stages.append)) for _ in range(2)]
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert set_up.running and set_up.stage == "first"
    callers[0].cancel()
    going.set()
    await callers[1]
    assert (done, stages) == ([1], ["first"])
    assert not set_up.running and set_up.stage == ""


async def test_a_failure_is_kept_until_the_next_try():
    set_up = SetUp()

    async def fails(report):
        raise OSError("disk full")

    async def works(report):
        assert set_up.fault == ""

    with pytest.raises(OSError):
        await set_up.run(fails, lambda stage: None)
    assert set_up.fault == "disk full" and not set_up.running
    await set_up.run(works, lambda stage: None)
    assert set_up.fault == ""
