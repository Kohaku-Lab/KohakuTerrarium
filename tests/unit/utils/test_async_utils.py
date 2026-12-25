"""Small helpers for tasks and threads."""

import asyncio
import threading
import time

import pytest

from kohakuterrarium.utils.async_utils import (
    cancel_tasks,
    end_tasks,
    let_loop_run,
    start_in_daemon_thread,
)


async def _never():
    await asyncio.Event().wait()


async def test_who_cancels_an_ending_task_gets_the_own_cancellation_back():
    """A cancel scope that does not know the error again lets it escape."""
    child = asyncio.create_task(_never())
    ending = asyncio.create_task(end_tasks(child))
    await asyncio.sleep(0)
    ending.cancel("by the scope")
    with pytest.raises(asyncio.CancelledError) as raised:
        await ending
    assert raised.value.args == ("by the scope",)
    assert child.cancelled()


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


async def test_a_thread_gives_the_value_or_the_error():
    def run(*call):
        return asyncio.wrap_future(start_in_daemon_thread(*call))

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
        assert await asyncio.wait_for(asyncio.to_thread(int, "5"), timeout=20) == 5
        assert not any(call.done() for call in calls)
        assert threads and all(thread.daemon for thread in threads)
        waiting = asyncio.wrap_future(calls[0])
        waiting.cancel()
        await asyncio.sleep(0)
        assert not calls[0].done(), "who gives up on the result does not end the call"
    finally:
        release.set()
    assert [call.result(timeout=20) for call in calls] == ["freed"] * 40
