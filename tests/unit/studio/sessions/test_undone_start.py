"""Taking back a failed start when that is cancelled or fails as well."""

import asyncio

import pytest

from kohakuterrarium.studio.sessions.undone_start import undone_on_failure


async def _start(undo):
    async with undone_on_failure(undo):
        raise ValueError("no start")


async def test_a_cancelled_caller_waits_until_the_start_is_taken_back():
    begun, go_on, there = asyncio.Event(), asyncio.Event(), {"creature"}

    async def undo():
        begun.set()
        await go_on.wait()
        there.clear()

    start = asyncio.create_task(_start(undo))
    await begun.wait()
    start.cancel()
    go_on.set()
    with pytest.raises(asyncio.CancelledError):
        await start
    assert not there


async def test_the_user_is_told_why_the_start_failed():
    async def undo():
        raise ConnectionError("the machine is away")

    with pytest.raises(ValueError, match="no start"):
        await _start(undo)
