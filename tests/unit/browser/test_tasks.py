"""Background work of the browser that outlives the call that began it."""

import asyncio
import gc

import pytest

from kohakuterrarium.browser.tasks import discard, outlast


async def test_a_late_failure_of_discarded_work_is_not_reported_as_unhandled():
    seen = []
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(lambda _loop, context: seen.append(context))

    async def stubborn():
        try:
            await asyncio.Event().wait()
        finally:
            raise RuntimeError("cleanup failed")

    task = asyncio.create_task(stubborn())
    await asyncio.sleep(0)
    discard(task)
    await asyncio.wait({task})
    del task
    gc.collect()
    await asyncio.sleep(0)
    loop.set_exception_handler(None)
    assert seen == []


class Work:
    """Work that began, and ends once ``go`` is set."""

    def __init__(self) -> None:
        self.go = asyncio.Event()
        self.done = asyncio.Event()

    async def run(self) -> None:
        await self.go.wait()
        self.done.set()


@pytest.mark.parametrize("cancels", [0, 1, 2])
async def test_outlast_finishes_the_work_and_then_raises_a_cancel(cancels):
    work = Work()
    caller = asyncio.create_task(outlast(work.run(), 30.0))
    for _ in range(cancels):
        await asyncio.sleep(0.01)
        caller.cancel()
    await asyncio.sleep(0.01)
    assert not caller.done()
    work.go.set()
    await asyncio.wait({caller}, timeout=10)
    assert work.done.is_set() and caller.cancelled() is (cancels > 0)


async def test_outlast_returns_at_its_bound_and_the_work_goes_on():
    work = Work()
    await outlast(work.run(), 0.05)
    assert not work.done.is_set()
    gc.collect()
    work.go.set()
    await asyncio.wait_for(work.done.wait(), 10)
