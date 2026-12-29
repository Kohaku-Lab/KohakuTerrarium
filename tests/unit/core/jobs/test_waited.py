"""A job somebody waits for, who may leave it to go on in the background."""

import asyncio

import pytest

from kohakuterrarium.core.jobs.waited import PromotionResult, WaitedJob


async def _boom():
    raise ValueError("oops")


async def test_the_wait_brings_what_the_job_brings():
    job = WaitedJob("j1", asyncio.create_task(asyncio.sleep(0, 42)))
    assert await job.wait() == 42
    # It has ended: nothing is left that could go on.
    assert not job.promote() and not job.promoted
    with pytest.raises(ValueError, match="oops"):
        await WaitedJob("j2", asyncio.create_task(_boom())).wait()


@pytest.mark.parametrize("moved", ["before the wait", "during the wait"])
async def test_a_job_that_goes_on_ends_the_wait(moved):
    release = asyncio.Event()
    job = WaitedJob("j1", asyncio.create_task(release.wait()))
    if moved == "before the wait":
        assert job.promote()
    waiter = asyncio.create_task(job.wait())
    await asyncio.sleep(0)
    if moved == "during the wait":
        assert job.promote()
    assert await asyncio.wait_for(waiter, 30) == PromotionResult("j1")
    assert job.promoted and not job.task.done()
    assert not job.promote()
    release.set()
    await job.task


async def test_who_stops_waiting_leaves_the_job_and_no_other_task():
    release = asyncio.Event()
    job = WaitedJob("j1", asyncio.create_task(release.wait()))
    before = asyncio.all_tasks()
    waiter = asyncio.create_task(job.wait())
    await asyncio.sleep(0)
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter
    await asyncio.sleep(0)
    assert not job.task.done()
    assert not asyncio.all_tasks() - before
    release.set()
    await job.task
