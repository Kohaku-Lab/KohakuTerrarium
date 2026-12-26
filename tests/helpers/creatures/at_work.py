"""A real turn that goes on for as long as a test needs one."""

import asyncio
from contextlib import asynccontextmanager

from kohakuterrarium.core.events import create_user_input_event


@asynccontextmanager
async def at_work(agent, content: str = "work"):
    """Have a turn of ``agent`` wait for its model until the block is left."""
    llm = agent.controller.llm
    begun, release, answer = asyncio.Event(), asyncio.Event(), llm.chat

    async def slowly(messages, **kwargs):
        begun.set()
        await release.wait()
        async for piece in answer(messages, **kwargs):
            yield piece

    llm.chat = slowly
    turn = asyncio.create_task(agent._process_event(create_user_input_event(content)))
    try:
        await asyncio.wait_for(begun.wait(), 10)
        llm.chat = answer
        yield turn
    finally:
        llm.chat = answer
        release.set()
        await asyncio.gather(turn, return_exceptions=True)
