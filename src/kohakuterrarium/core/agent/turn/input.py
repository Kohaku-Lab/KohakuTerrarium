"""Configured-input polling: lines reach the agent as they are read."""

import asyncio

from kohakuterrarium.core.agent.notes.parts import teller
from kohakuterrarium.packages.installed.at_fault import package_of
from kohakuterrarium.session.command_answers import keep_answer
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import in_steps, part

logger = get_logger(__name__)

# How long a stopped input may take to end a read by itself.
INPUT_READ_GRACE_SECONDS = 0.5

# An input that answers at once, so often in a row, is asked more slowly from then on.
_AT_ONCE = 32
_NOTHING_SECONDS = 0.01
_SLOWER_SECONDS = 0.1


async def drive_input(agent, *, startup: bool = False) -> None:
    """Poll configured input and hand each line to the agent at once.

    A command that needs an idle agent waits for the running turn, and what was
    read after it waits behind it. With ``serial_turns`` every line is a turn of
    its own.
    """

    async def start() -> None:
        if startup:
            await agent._fire_startup_trigger()
            agent._startup_settled.set()

    if not getattr(agent.input, "supports_busy_commands", False):
        await start()
        await _read_inputs(agent, agent._process_event)
        return

    queue = asyncio.Queue()
    turns: set[asyncio.Task] = set()
    failed: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    def turn_ended(turn: asyncio.Task) -> None:
        turns.discard(turn)
        queue.task_done()
        if turn.cancelled() or failed.done():
            return
        if (error := turn.exception()) is not None:
            failed.set_exception(error)

    async def turns_ended() -> None:
        while turns:
            await asyncio.wait(turns)
        async with agent._processing_lock:
            pass

    async def wait_until_idle() -> None:
        await queue.join()
        async with agent._processing_lock:
            pass

    async def enqueue(event) -> None:
        queue.put_nowait(event)

    async def read() -> None:
        await _read_inputs(agent, enqueue, settled=queue.join)
        queue.put_nowait(None)

    async def process() -> None:
        await start()
        while True:
            event = await queue.get()
            handed_over = False
            try:
                if event is None:
                    await turns_ended()
                    return
                if event.context.pop("deferred_input_command", False):
                    await turns_ended()
                    result = await agent.input.run_deferred_command(event.content)
                    if result is not None:
                        keep_answer(agent, event.content, result)
                        # A command that stopped the agent ended the reading too.
                        exits = getattr(agent.input, "_exit_requested", False)
                        if exits or not agent._running:
                            return
                        if result.consumed:
                            continue
                        if result.output:
                            event.content = result.output
                turn = asyncio.create_task(agent._process_event(event))
                turns.add(turn)
                turn.add_done_callback(turn_ended)
                handed_over = True
                if getattr(agent.input, "serial_turns", False):
                    await turns_ended()
            finally:
                if not handed_over:
                    queue.task_done()

    input_module = agent.input
    previous_waiter = input_module.command_idle_waiter
    input_module.command_idle_waiter = wait_until_idle
    processor = asyncio.create_task(process())
    reader = asyncio.create_task(read())
    tasks = [reader, processor]
    try:
        done, _ = await asyncio.wait(
            [*tasks, failed], return_when=asyncio.FIRST_COMPLETED
        )
        if reader in done and processor not in done and failed not in done:
            reader.result()
            done, _ = await asyncio.wait(
                [processor, failed], return_when=asyncio.FIRST_COMPLETED
            )
        for task in done:
            task.result()
    finally:
        input_module.command_idle_waiter = previous_waiter
        failed.cancel()
        tasks += turns
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class _Read:
    """One ``get_input()`` call that is being waited for, and who waits."""

    def __init__(self) -> None:
        self.task = asyncio.current_task()
        self.over = asyncio.Event()
        self.ended_by_stop = False


async def _next_event(agent, of):
    """The next event of the input, or None when the agent stopped before one came."""
    read = agent._input_read = _Read()
    try:
        return await in_steps(of, agent.input.get_input)
    except asyncio.CancelledError:
        if not read.ended_by_stop:
            raise
        if hasattr(read.task, "uncancel"):
            read.task.uncancel()
        return None
    finally:
        agent._input_read = None
        read.over.set()


async def stop_input(agent, caller: asyncio.Task | None) -> None:
    """Stop the configured input and end a read that still waits for a message.

    ``caller`` stops the agent; a read that does so itself goes on.
    """
    try:
        await agent.input.stop()
    finally:
        read = getattr(agent, "_input_read", None)
        if read is not None and read.task is not caller:
            try:
                await asyncio.wait_for(read.over.wait(), INPUT_READ_GRACE_SECONDS)
            except asyncio.TimeoutError:
                read.ended_by_stop = True
                read.task.cancel()


def end_input_read(agent) -> None:
    """End a read of the configured input that waits for a message nobody will take."""
    read = getattr(agent, "_input_read", None)
    if read is not None and read.task is not asyncio.current_task():
        read.ended_by_stop = True
        read.task.cancel()


def _slowed(agent) -> None:
    """Log that the input answers at once, with the package it is from."""
    logger.warning(
        "The input never waits, so it is asked more slowly",
        input=type(agent.input).__name__,
        package=package_of(agent.input),
    )


async def _read_inputs(agent, dispatch, settled=None) -> None:
    """Read events until shutdown and dispatch each accepted input.

    An input that returned ``_AT_ONCE`` times without ever waiting is held to its
    events: the next is read once ``settled`` says that those before are done.
    """
    at_once = 0
    of = part(type(agent.input).__name__, agent.input, tell=teller(agent), ends=False)
    while agent._running:
        waited: list[bool] = []
        asyncio.get_running_loop().call_soon(waited.append, True)
        event = await _next_event(agent, of)
        at_once = 0 if waited else at_once + 1
        if at_once == _AT_ONCE:
            _slowed(agent)
        if event is None:
            if getattr(agent.input, "exit_requested", False):
                logger.info("Exit requested")
                return
            slow = at_once >= _AT_ONCE
            await asyncio.sleep(_SLOWER_SECONDS if slow else _NOTHING_SECONDS)
            continue
        logger.info(
            "Input received, processing event",
            event_type=event.type,
            content=f"{len(event.get_text_content())} chars",
        )
        await dispatch(event)
        if at_once >= _AT_ONCE and settled is not None:
            await settled()
