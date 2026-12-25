"""Waiting for what a call left running in the background of the event loop."""

import asyncio


async def background_work_done(timeout: float = 10) -> None:
    """Return once every other task of this loop has ended, however it ended."""
    others = asyncio.all_tasks() - {asyncio.current_task()}
    while others:
        await asyncio.wait_for(asyncio.wait(others), timeout)
        others = asyncio.all_tasks() - {asyncio.current_task()}


async def others_wait() -> None:
    """Let every other task run until it waits for something from outside."""
    for _ in range(50):
        await asyncio.sleep(0.001)
