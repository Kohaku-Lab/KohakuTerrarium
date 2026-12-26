"""Configured input reaches the agent at once; commands that need it idle wait."""

import asyncio
import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.user_commands.exit import ExitCommand
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent.turn.input import drive_input
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.user_command.base import (
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terminal.textual.input import TUIInput
from kohakuterrarium.testing.llm import ScriptedLLM


class Command:
    aliases = ["aside"]

    def __init__(self, safe, calls):
        self.safe_while_busy = safe
        self.calls = calls

    async def execute(self, args, context):
        self.calls.append(args)
        return UserCommandResult(consumed=True)


class _Turns:
    """Tells when no turn runs, which is as long as nobody holds ``lock``."""

    def __init__(self, lock=None):
        self.lock = lock or asyncio.Lock()

    async def until_idle(self):
        async with self.lock:
            pass


@pytest.mark.asyncio
async def test_lines_reach_the_agent_at_once_and_commands_wait_for_idle():
    lines = asyncio.Queue()
    calls = []
    started = asyncio.Event()
    release = asyncio.Event()
    module = TUIInput()
    module._running = True
    module._tui = SimpleNamespace(get_input=lambda prompt: lines.get())
    module.set_user_commands(
        {"btw": Command(True, calls), "clear": Command(False, calls)},
        UserCommandContext(),
    )
    # Each command owns only its own alias.
    module._command_alias_map = {"aside": "btw"}
    processed = []
    lock = asyncio.Lock()

    async def process(event):
        processed.append(event.content)
        async with lock:
            started.set()
            await release.wait()

    agent = SimpleNamespace(
        input=module, _running=True, _process_event=process, loop=_Turns(lock)
    )
    task = asyncio.create_task(drive_input(agent))
    try:
        await lines.put("main")
        await asyncio.wait_for(started.wait(), 10)
        await lines.put("/aside side")
        for _ in range(20):
            await asyncio.sleep(0)
        assert calls == ["side"]
        assert not task.done()
        await lines.put("next")
        await lines.put("/clear clear")
        await lines.put("/aside later")
        await lines.put("last")
        await lines.put("")
        for _ in range(20):
            await asyncio.sleep(0)
        assert calls == ["side", "later"]
        assert processed == ["main", "next"]
        release.set()
        for _ in range(20):
            await asyncio.sleep(0)
        assert processed == ["main", "next", "last"]
        assert calls == ["side", "later", "clear"]
        await lines.put("")
        await asyncio.wait_for(task, 10)
        assert module.command_idle_waiter is None
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_piped_lines_are_turns_of_their_own():
    lines = asyncio.Queue()
    module = TUIInput()
    module.serial_turns = True
    module._running = True
    module._tui = SimpleNamespace(get_input=lambda prompt: lines.get())
    running, seen = [], []

    async def process(event):
        running.append(event.content)
        seen.append(list(running))
        await asyncio.sleep(0.01)
        running.remove(event.content)

    agent = SimpleNamespace(
        input=module,
        _running=True,
        _process_event=process,
        loop=_Turns(),
    )
    for line in ("one", "two", "three", ""):
        lines.put_nowait(line)
    await asyncio.wait_for(drive_input(agent), 10)
    assert seen == [["one"], ["two"], ["three"]]


@pytest.mark.asyncio
async def test_eof_during_deferred_command_does_not_drop_following_input():
    lines = asyncio.Queue()
    started, release = asyncio.Event(), asyncio.Event()
    processed = []

    class SlowCommand(Command):
        async def execute(self, args, context):
            started.set()
            await release.wait()
            return UserCommandResult(consumed=True)

    module = TUIInput()
    module._running = True
    module._tui = SimpleNamespace(get_input=lambda prompt: lines.get())
    module.set_user_commands({"slow": SlowCommand(False, [])}, UserCommandContext())

    async def process(event):
        processed.append(event.content)

    agent = SimpleNamespace(
        input=module,
        _running=True,
        _process_event=process,
        loop=_Turns(),
    )
    task = asyncio.create_task(drive_input(agent))
    try:
        await lines.put("/slow")
        await asyncio.wait_for(started.wait(), 10)
        await lines.put("after command")
        await lines.put("")
        for _ in range(20):
            await asyncio.sleep(0)
        assert module.exit_requested
        release.set()
        await asyncio.wait_for(task, 10)
        assert processed == ["after command"]
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_deferred_exit_reaps_pending_reader():
    lines = asyncio.Queue()
    module = TUIInput()
    module._running = True
    module._tui = SimpleNamespace(get_input=lambda prompt: lines.get())
    module.set_user_commands(
        {"exit": ExitCommand()}, UserCommandContext(input_module=module)
    )
    agent = SimpleNamespace(input=module, _running=True, loop=_Turns())
    await lines.put("/exit")
    await asyncio.wait_for(drive_input(agent), 10)
    assert module.exit_requested
    assert module.command_idle_waiter is None


@pytest.mark.asyncio
async def test_failed_turn_cancels_pending_read_and_restores_waiter():
    lines = asyncio.Queue()
    module = TUIInput()
    module._running = True
    module._tui = SimpleNamespace(get_input=lambda prompt: lines.get())

    async def fail(event):
        raise ValueError("failed turn")

    agent = SimpleNamespace(
        input=module,
        _running=True,
        _process_event=fail,
        loop=_Turns(),
    )
    await lines.put("main")
    with pytest.raises(ValueError, match="failed turn"):
        await asyncio.wait_for(drive_input(agent), 1)
    assert module.command_idle_waiter is None


@pytest.mark.asyncio
async def test_startup_barrier_keeps_normal_input_queued_but_admits_btw():
    lines = asyncio.Queue()
    calls = []
    started, release, settled = asyncio.Event(), asyncio.Event(), asyncio.Event()
    module = TUIInput()
    module._running = True
    module._tui = SimpleNamespace(get_input=lambda prompt: lines.get())
    module.set_user_commands({"btw": Command(True, calls)}, UserCommandContext())
    processed = []

    async def startup():
        started.set()
        await release.wait()

    async def process(event):
        assert settled.is_set()
        processed.append(event.content)

    agent = SimpleNamespace(
        input=module,
        _running=True,
        _process_event=process,
        loop=_Turns(),
        _fire_startup_trigger=startup,
        _startup_settled=settled,
    )
    task = asyncio.create_task(drive_input(agent, startup=True))
    try:
        await asyncio.wait_for(started.wait(), 10)
        await lines.put("main")
        await lines.put("/btw question")
        for _ in range(20):
            await asyncio.sleep(0)
        assert calls == ["question"]
        assert not settled.is_set()
        assert processed == []
        release.set()
        await lines.put("")
        await asyncio.wait_for(task, 10)
        assert settled.is_set()
        assert processed == ["main"]
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


class _Webhook(BaseInputModule):
    """Waits for a message that never comes and, unless ``deaf``, hears a stop."""

    def __init__(self, deaf):
        super().__init__()
        self.deaf = deaf
        self.waits = asyncio.Event()
        self.closed = asyncio.Event()

    async def _on_stop(self):
        self.closed.set()

    async def get_input(self):
        self.waits.set()
        await (asyncio.Event() if self.deaf else self.closed).wait()


@pytest.mark.asyncio
@pytest.mark.parametrize("deaf", [True, False])
async def test_a_stop_ends_an_agent_whose_input_waits_for_a_message(deaf):
    module = _Webhook(deaf)
    agent = Agent(
        AgentConfig(name="hook", system_prompt="S"),
        llm=ScriptedLLM(["unused"]),
        input_module=module,
    )
    running = asyncio.create_task(agent.run_forever())
    await asyncio.wait_for(module.waits.wait(), 10)
    await agent.stop()
    # It ends as after any other last message, not as a cancelled task.
    assert await asyncio.wait_for(running, 3) is None


class _NeverWaits(BaseInputModule):
    """Gives ``answers`` one after the other without ever waiting, then asks to end."""

    def __init__(self, answers) -> None:
        super().__init__()
        self.answers = answers
        self.asked: list[float] = []

    async def get_input(self):
        self.asked.append(time.monotonic())
        if len(self.asked) > len(self.answers):
            self.exit_requested = True
            return None
        return self.answers[len(self.asked) - 1]


async def test_an_input_that_never_waits_is_asked_more_slowly():
    """One that has nothing takes no processor; one that always has something runs no
    further ahead than the agent works."""
    idle = _NeverWaits([None] * 36)
    agent = SimpleNamespace(input=idle, _running=True, _process_event=None)
    await asyncio.wait_for(drive_input(agent), 20)
    assert idle.asked[-1] - idle.asked[-3] > 0.15

    ahead = []
    busy = _NeverWaits([create_user_input_event(str(n)) for n in range(60)])

    async def process(event):
        ahead.append(len(busy.asked) - int(event.content))
        await asyncio.sleep(0)

    agent = SimpleNamespace(input=busy, _running=True, _process_event=process)
    await asyncio.wait_for(drive_input(agent), 20)
    assert len(ahead) == 60 and max(ahead[-20:]) == 1
