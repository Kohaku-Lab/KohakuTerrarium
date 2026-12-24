"""Reading saved sessions has threads of its own, beside those of the rest."""

import asyncio
import concurrent.futures
import contextvars
import threading

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.routes.persistence._executor import run_in_persistence_executor


async def test_runs_on_a_different_pool_than_to_thread():
    """Persistence work completes while every ``to_thread`` worker is held.

    Each default-pool worker blocks on an event the test sets only after
    the persistence call returns, so a shared pool can never run it.
    """
    loop = asyncio.get_running_loop()
    default_pool = concurrent.futures.ThreadPoolExecutor()
    loop.set_default_executor(default_pool)
    pool_size = default_pool._max_workers
    held = threading.Event()
    starver_threads: set[int] = set()

    def _hold():
        starver_threads.add(threading.get_ident())
        held.wait(30)

    gathered = asyncio.gather(*(asyncio.to_thread(_hold) for _ in range(pool_size)))
    try:
        for _ in range(1000):
            if len(starver_threads) == pool_size:
                break
            await asyncio.sleep(0.01)
        assert len(starver_threads) == pool_size, "default pool never saturated"
        persist_thread = await asyncio.wait_for(
            run_in_persistence_executor(threading.get_ident), timeout=10
        )
        assert persist_thread not in starver_threads
    finally:
        held.set()
        await gathered
        default_pool.shutdown(wait=True)


async def test_a_call_sees_the_context_of_its_caller():
    name = contextvars.ContextVar("name", default="nobody")
    name.set("alice")
    assert await run_in_io_executor(name.get) == "alice"
