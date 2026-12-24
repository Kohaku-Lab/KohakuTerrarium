"""Small helpers for tasks, retries and threads."""

import asyncio
import threading
import time

import pytest

from kohakuterrarium.utils.async_utils import (
    AsyncQueue,
    cancel_tasks,
    collect_async_iterator,
    first_result,
    gather_with_concurrency,
    let_loop_run,
    retry_async,
    run_with_timeout,
    start_in_daemon_thread,
    to_thread,
)


async def _value(value):
    return value


async def _never():
    await asyncio.Event().wait()


async def _fails():
    raise LookupError("no")


async def test_let_loop_run_lets_a_task_with_a_due_timer_run():
    ran = []

    async def waiting():
        await asyncio.sleep(0.001)
        ran.append("timer")

    task = asyncio.create_task(waiting())
    await asyncio.sleep(0)
    time.sleep(0.03)
    assert ran == []
    await let_loop_run()
    assert ran == ["timer"]
    await task


async def test_a_timeout_gives_the_default_and_an_error_goes_through():
    assert await run_with_timeout(_value(42), timeout=5) == 42
    assert await run_with_timeout(_never(), timeout=0.01) is None
    assert await run_with_timeout(_never(), timeout=0.01, default="d") == "d"
    with pytest.raises(LookupError):
        await run_with_timeout(_fails(), timeout=5)


async def test_gather_keeps_the_order_the_errors_and_the_limit():
    running, peak = 0, 0

    async def work(number):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        for _ in range(3):
            await asyncio.sleep(0)
        running -= 1
        return number

    jobs = [work(0), _fails(), *(work(number) for number in range(2, 6))]
    results = await gather_with_concurrency(2, *jobs)
    assert isinstance(results.pop(1), LookupError)
    assert (results, peak) == ([0, 2, 3, 4, 5], 2)


async def test_cancelled_tasks_have_ended_and_are_forgotten():
    ended = asyncio.Event()

    async def pending():
        try:
            await _never()
        finally:
            ended.set()

    task = asyncio.create_task(pending())
    await asyncio.sleep(0)
    tasks = {task}
    await cancel_tasks(tasks)
    assert task.cancelled() and ended.is_set() and tasks == set()


@pytest.mark.parametrize(
    "fails, options, waits",
    [
        (0, {}, []),
        (3, {"base_delay": 1.0, "max_delay": 3.0}, [1.0, 2.0, 3.0]),
        (3, {"base_delay": 0.5, "exponential": False}, [0.5, 0.5, 0.5]),
        (4, {"base_delay": 1.0, "max_attempts": 3}, None),
    ],
)
async def test_retries(monkeypatch, fails, options, waits):
    slept, calls = [], []

    async def sleep(seconds):
        slept.append(seconds)

    async def work(a, *, b):
        calls.append(a + b)
        if len(calls) <= fails:
            raise RuntimeError(f"attempt {len(calls)}")
        return a + b

    monkeypatch.setattr(asyncio, "sleep", sleep)
    options = {"max_attempts": 5, **options}
    if waits is None:
        with pytest.raises(RuntimeError, match="attempt 3"):
            await retry_async(work, 1, b=2, **options)
        assert len(calls) == 3
        return
    assert await retry_async(work, 1, b=2, **options) == 3
    assert slept == waits


async def test_an_iterator_is_collected_up_to_a_number():
    async def numbers():
        for number in range(5):
            yield number

    assert await collect_async_iterator(numbers()) == [0, 1, 2, 3, 4]
    assert await collect_async_iterator(numbers(), max_items=3) == [0, 1, 2]


async def test_the_first_to_end_decides_and_the_others_are_cancelled():
    ended = []

    async def slow():
        try:
            await _never()
        except asyncio.CancelledError:
            ended.append("cancelled")
            raise

    assert await first_result(_value("winner"), slow()) == "winner"
    with pytest.raises(LookupError):
        await first_result(_fails(), slow())
    with pytest.raises(asyncio.TimeoutError):
        await first_result(slow(), timeout=0.01)
    await asyncio.sleep(0)
    assert "cancelled" in ended


async def test_a_queue_with_times_and_batches():
    queue = AsyncQueue(maxsize=3)
    for take in (queue.get(timeout=0.01), queue.get_batch(max_items=3, timeout=0.01)):
        with pytest.raises(asyncio.TimeoutError):
            await take
    for number in range(3):
        queue.put_nowait(number)
    with pytest.raises(asyncio.TimeoutError):
        await queue.put("no room", timeout=0.01)
    assert await queue.get_batch(max_items=2) == [0, 1]
    assert (queue.qsize(), queue.empty()) == (1, False)
    assert await queue.get_batch(max_items=9, timeout=5) == [2]
    assert queue.empty()
    for _ in range(3):
        queue.task_done()
    await asyncio.wait_for(queue.join(), 5)


async def test_a_thread_gives_the_value_or_the_error():
    for run in (
        to_thread,
        lambda *call: asyncio.wrap_future(start_in_daemon_thread(*call)),
    ):
        assert await run(divmod, 7, 2) == (3, 1)
        with pytest.raises(ValueError, match="invalid literal"):
            await run(int, "x")


async def test_stuck_calls_hold_no_shared_worker_and_no_exit():
    release = threading.Event()
    threads = []

    def stuck():
        threads.append(threading.current_thread())
        release.wait(30)
        return "freed"

    calls = [start_in_daemon_thread(stuck) for _ in range(40)]
    try:
        assert await asyncio.wait_for(to_thread(int, "5"), timeout=20) == 5
        assert not any(call.done() for call in calls)
        assert threads and all(thread.daemon for thread in threads)
        waiting = asyncio.wrap_future(calls[0])
        waiting.cancel()
        await asyncio.sleep(0)
        assert not calls[0].done(), "who gives up on the result does not end the call"
    finally:
        release.set()
    assert [call.result(timeout=20) for call in calls] == ["freed"] * 40
