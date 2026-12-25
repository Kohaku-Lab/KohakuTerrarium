"""A real agent whose tool waits on a gate, so messages queue behind a running turn."""

import asyncio
from contextlib import asynccontextmanager

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until

CALL_GATE = "[/gate][gate/]"


class GateTool(BaseTool):
    """Direct tool that reports when it runs and returns once released."""

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    @property
    def tool_name(self) -> str:
        return "gate"

    @property
    def description(self) -> str:
        return "Waits until the test opens the gate."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self.started.set()
        await self.release.wait()
        return ToolResult(output="gate opened")


class QueuedTurns:
    """Drive one agent the way a chat client does: send, queue, interrupt."""

    def __init__(self, agent: Agent, gate: GateTool) -> None:
        self.agent = agent
        self.gate = gate
        self._turns: list[asyncio.Task] = []

    @property
    def llm(self) -> ScriptedLLM:
        return self.agent.llm

    def send(self, *events) -> None:
        """Deliver events in one tick; a string is a typed user message."""
        for event in events:
            if isinstance(event, (str, list)):
                event = create_user_input_event(event, source="web")
            self._turns.append(asyncio.create_task(self.agent._process_event(event)))

    async def start(self, content) -> None:
        """Send a message and wait until its turn is inside the gate tool."""
        self.gate.started.clear()
        self.send(content)
        await asyncio.wait_for(self.gate.started.wait(), 10)

    async def join(self, content) -> None:
        """Queue a message at the gate; the tool ends before the turn takes it.

        The message moves the tool to the background, so both join together.
        """
        agent = self.agent
        take = agent._drain_mid_turn_pending_inputs

        async def take_both(controller, **how):
            self.gate.release.set()
            await wait_until(
                lambda: agent._event_inbox.has_event(
                    lambda e: e.type == "tool_complete"
                )
            )
            agent._drain_mid_turn_pending_inputs = take
            return await take(controller, **how)

        agent._drain_mid_turn_pending_inputs = take_both
        self.send(content)
        await self.settle()

    async def join_first(self, content) -> None:
        """Queue a message at the gate; the tool ends once the turn is over."""
        self.send(content)
        await self.settle()
        calls = self.llm.call_count
        self.gate.release.set()
        await wait_until(lambda: self.llm.call_count > calls, timeout=10)
        await self.settle()

    def background(self, work) -> asyncio.Task:
        """Run ``work`` beside the test; :meth:`settle` waits for it too."""
        task = asyncio.create_task(work)
        self._turns.append(task)
        return task

    async def settle(self) -> None:
        """Wait until every sent message has been taken and its turn has ended."""
        await asyncio.wait_for(asyncio.gather(*self._turns), 20)
        await wait_until(lambda: not self.agent.is_processing, timeout=20)

    async def close(self) -> None:
        self.gate.release.set()
        for turn in self._turns:
            if not turn.done():
                turn.cancel()
        await asyncio.gather(*self._turns, return_exceptions=True)
        await self.agent.stop()


@asynccontextmanager
async def queued_turns(tmp_path, llm, *, store=None, name="queued", **config):
    """Run a started agent around ``llm``, optionally recording into ``store``."""
    if not isinstance(llm, ScriptedLLM):
        llm = ScriptedLLM(llm)
    settings = {
        "name": name,
        "agent_path": tmp_path,
        "system_prompt": "Test queued messages.",
        "include_hints_in_prompt": False,
        "tool_format": "bracket",
        "input": InputConfig(type="none"),
        "output": OutputConfig(type="none"),
        **config,
    }
    agent = await Agent.build(
        AgentConfig(**settings), llm=llm, pwd=tmp_path, io="headless"
    )
    gate = GateTool()
    agent.registry.register_tool(gate)
    agent.executor.register_tool(gate)
    if store is not None:
        agent.attach_session_store(store)
    await agent.start()
    turns = QueuedTurns(agent, gate)
    try:
        yield turns
    finally:
        await turns.close()


def user_contents(request) -> list:
    """Contents of the user messages in one logged model request, oldest first."""
    return [message["content"] for message in request if message["role"] == "user"]


def typed_contents(agent) -> list:
    """Contents of the user messages the agent's conversation holds."""
    return [
        message.content
        for message in agent.controller.conversation.get_messages()
        if message.role == "user"
    ]
