"""Path hints stand beside the user's message and leave the requests before it alone."""

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.user_commands.clear import ClearCommand
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.responses.ws import ResponsesWSSession
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.skills.hints import inject_skill_path_hint
from kohakuterrarium.skills.paths import SkillPathScanner
from kohakuterrarium.skills.registry import Skill, SkillRegistry
from kohakuterrarium.testing.llm import ScriptedLLM


def configure_skills(agent, tmp_path):
    (tmp_path / "example.py").write_text("pass\n")
    agent.skills = SkillRegistry()
    skill = Skill("inspect", "Inspect Python files", "Instructions", paths=["*.py"])
    agent.skills.add(skill)
    agent.skill_path_scanner = SkillPathScanner()
    return skill


@pytest.fixture
async def agent(tmp_path):
    agent = await Agent.build(
        AgentConfig(name="hint-test", system_prompt="Test"),
        llm=ScriptedLLM(["OK"]),
        io="headless",
        pwd=tmp_path,
    )
    configure_skills(agent, tmp_path)
    await agent.start()
    try:
        yield agent
    finally:
        await agent.stop()


async def test_a_hint_is_read_once_and_again_only_when_it_changed(agent):
    def newest():
        return str(agent.llm.last_messages[-1]["content"])

    await agent.run("first")
    assert "**inspect**" in newest() and newest().endswith("first")
    await agent.run("second")
    assert newest() == "second"
    agent.skills.get("inspect").description = "Changed guidance"
    await agent.run("third")
    assert "Changed guidance" in newest()
    agent.skills.disable("inspect")
    await agent.run("fourth")
    assert newest() == "fourth"
    # A hint that waits goes when nothing matches any more.
    agent.skills.enable("inspect")
    agent.skills.get("inspect").description = "Waiting guidance"
    inject_skill_path_hint(agent)
    agent.skills.disable("inspect")
    await agent.run("fifth")
    assert newest() == "fifth"


async def test_background_work_brings_no_hint_and_a_user_beside_it_does(agent):
    background = TriggerEvent(type="tool_complete", content="done")
    await agent._begin_batch([background])
    await agent._process_event(TriggerEvent(type="trigger", content="Background"))
    assert "## Skill Context" not in str(agent.llm.last_messages)
    await agent.run("A user")
    assert "## Skill Context" in str(agent.llm.last_messages)
    # What was cleared away can be told again.
    result = await ClearCommand().execute("--force", UserCommandContext(agent=agent))
    assert result.error is None
    await agent.run("Another")
    assert "## Skill Context" in str(agent.llm.last_messages[-1])


class _Connection:
    def __init__(self):
        self.sent = []

    async def enter(self):
        return self

    async def close(self):
        pass

    async def send(self, event):
        self.sent.append(deepcopy(event))

    def __aiter__(self):
        async def events():
            n = len(self.sent)
            if n <= 2:
                yield SimpleNamespace(
                    type="response.output_item.done",
                    item=SimpleNamespace(
                        type="function_call",
                        call_id=f"call_{n}",
                        name="inspect",
                        arguments="{}",
                    ),
                )
            else:
                yield SimpleNamespace(type="response.output_text.delta", delta="Done")
            yield SimpleNamespace(
                type="response.completed",
                response=SimpleNamespace(id=f"response_{n}", usage=None),
            )

        return events()


class _InspectTool(BaseTool):
    def __init__(self, skill):
        super().__init__()
        self.skill = skill
        self.calls = 0

    @property
    def tool_name(self):
        return "inspect"

    @property
    def description(self):
        return "Inspect synthetic files"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self.calls += 1
        self.skill.description = "Changed between tool calls"
        return ToolResult(output="Result", exit_code=0)


@pytest.mark.real_llm_provider
async def test_native_tool_continuations_keep_hint_and_send_only_delta(tmp_path):
    provider = OpenAIProvider(api_key="test", model="synthetic", websocket_mode=True)
    connection = _Connection()
    provider._ws_session = ResponsesWSSession(lambda: connection)
    agent = await Agent.build(
        AgentConfig(name="hint-ws", system_prompt="Test", tool_format="native"),
        llm=provider,
        io="headless",
        pwd=tmp_path,
    )
    skill = configure_skills(agent, tmp_path)
    tool = _InspectTool(skill)
    agent.registry.register_tool(tool)
    agent.executor.register_tool(tool)
    await agent.start()
    try:
        result = await agent.run("Inspect the files")
        assert result.text == "Done"
        assert tool.calls == 2
        assert len(connection.sent) == 3
        hint = connection.sent[0]["input"][0]
        assert "Inspect Python files" in str(hint)
        for n, request in enumerate(connection.sent[1:], 1):
            assert request.get("previous_response_id") == f"response_{n}"
            assert [item["type"] for item in request["input"]] == [
                "function_call_output"
            ]
            assert request["input"][0]["call_id"] == f"call_{n}"
        # Changed guidance comes with the next message, which is all that is sent.
        await agent.run("Follow up")
        assert connection.sent[3]["previous_response_id"] == "response_3"
        assert "Changed between tool calls" in str(connection.sent[3]["input"])
        await agent.run("Unchanged guidance")
        assert connection.sent[4]["previous_response_id"] == "response_4"
        assert "## Skill Context" not in str(connection.sent[4]["input"])
    finally:
        await agent.stop()
        await provider.close()


@pytest.mark.parametrize("cancel", [False, True])
async def test_next_user_refreshes_hint_after_error_or_cancellation(tmp_path, cancel):
    class InterruptedLLM(ScriptedLLM):
        def __init__(self):
            super().__init__(["Done"])
            self.started = asyncio.Event()
            self.release = asyncio.Event()

        async def chat(self, messages, **kwargs):
            if not self.started.is_set():
                self.started.set()
                await self.release.wait()
                raise RuntimeError("Synthetic failure")
            async for piece in super().chat(messages, **kwargs):
                yield piece

    llm = InterruptedLLM()
    agent = await Agent.build(
        AgentConfig(name="hint-interrupt", system_prompt="Test"),
        llm=llm,
        io="headless",
        pwd=tmp_path,
    )
    configure_skills(agent, tmp_path)
    await agent.start()
    try:
        turn = asyncio.create_task(agent.run("First", raise_on_error=False))
        await asyncio.wait_for(llm.started.wait(), 2)
        agent.skills.disable("inspect")
        if cancel:
            await agent.interrupt_and_wait()
        else:
            llm.release.set()
        first = await asyncio.wait_for(turn, 2)
        assert first.status == ("interrupted" if cancel else "error")
        assert (await agent.run("Next user")).text == "Done"
        assert "## Skill Context" not in str(llm.last_messages[-1])
    finally:
        llm.release.set()
        await agent.stop()
