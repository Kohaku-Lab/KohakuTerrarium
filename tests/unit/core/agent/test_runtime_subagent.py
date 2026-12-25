"""A sub-agent added to a built agent is as callable as one from its config."""

import asyncio
import json

import pytest

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, SubAgentConfigItem
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.session.resume.resume import resume_agent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.modules.subagent.runs import calling, run_of

VIEWER = SubAgentConfig(name="viewer", description="Looks at things.", tools=[])


class _LLM(ScriptedLLM):
    """Calls ``viewer`` for a ``call`` input in the agent's format; answers the rest."""

    def __init__(self, native: bool) -> None:
        super().__init__()
        self.native = native
        self.offered: list[str] = []
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        self.call_log.append(self._normalize_messages(messages))
        last = str(self.call_log[-1][-1]["content"])
        self.last_tool_calls = []
        if last == "look":
            yield "seen by viewer"
            return
        self.offered = [schema.name for schema in kwargs.get("tools") or []]
        if not last.endswith("call"):
            yield "done"
        elif self.native:
            self.last_tool_calls = [
                NativeToolCall(id="c1", name="viewer", arguments='{"task": "look"}')
            ]
            yield ""
        else:
            yield "[/viewer]look[viewer/]"

    @property
    def system(self) -> str:
        return self.call_log[-1][0]["content"]


def _agent(tmp_path, llm, **kwargs) -> Agent:
    config = AgentConfig(
        name="host",
        tools=[],
        plugins=[],
        fork_enabled=False,
        tool_format="native" if llm.native else "bracket",
        **kwargs.pop("config", {}),
    )
    return Agent(config, llm=llm, pwd=str(tmp_path), **kwargs)


async def _call(agent: Agent) -> str:
    """Ask for the sub-agent; return the history once its result is delivered."""
    assert (await agent.run("call", timeout=20)).ok
    for _ in range(1000):
        seen = json.dumps(agent.controller.conversation.to_messages())
        if "seen by viewer" in seen:
            break
        await asyncio.sleep(0.01)
    return seen


@pytest.mark.parametrize("native", [True, False])
@pytest.mark.parametrize("source", ["config", "build", "runtime"])
async def test_subagent_is_callable_wherever_it_came_from(tmp_path, native, source):
    llm = _LLM(native)
    item = SubAgentConfigItem(
        name="viewer", type="custom", description=VIEWER.description
    )
    agent = _agent(
        tmp_path,
        llm,
        config={"subagents": [item]} if source == "config" else {},
        subagents=[VIEWER] if source == "build" else None,
    )
    async with agent:
        if source == "runtime":
            assert (await agent.run("hello", timeout=20)).ok
            assert "viewer" not in llm.offered and "`viewer`" not in llm.system
            agent.add_subagent(VIEWER)
        seen = await _call(agent)
        assert "seen by viewer" in seen
        assert "not registered" not in seen
        assert (await agent.run("hello", timeout=20)).ok
        if native:
            assert llm.offered.count("viewer") == 1
        else:
            assert str(llm.call_log[-1]).count("- `viewer`: Looks at things.") == 1


@pytest.mark.parametrize("native", [True, False])
async def test_removed_subagent_is_gone_from_the_next_turn(tmp_path, native):
    llm = _LLM(native)
    async with _agent(tmp_path, llm, subagents=[VIEWER]) as agent:
        assert agent.subagents == ["viewer"]
        assert agent.remove_subagent("viewer") is True
        assert agent.remove_subagent("viewer") is False
        assert agent.subagents == agent.registry.list_subagents() == []
        assert (await agent.run("hello", timeout=20)).ok
        assert "viewer" not in llm.offered and "viewer" not in llm.system
        assert (await agent.run("call", timeout=20)).ok
        assert agent.subagent_manager._jobs == {}
        if native:
            # Providers refuse a call that no result follows.
            (result,) = [m for m in llm.call_log[-1] if m["role"] == "tool"]
            assert result["tool_call_id"] == "c1" and "viewer" in result["content"]


async def test_same_name_replaces_and_survives_plugin_refreshes(tmp_path):
    class Hides(BasePlugin):
        name = "hides"

    llm = _LLM(native=True)
    async with _agent(tmp_path, llm, subagents=[VIEWER]) as agent:
        other = SubAgentConfig(name="viewer", description="Second one.", tools=[])
        agent.add_subagent(other)
        await agent.add_plugin(Hides())
        agent.refresh_plugin_tools()
        agent.refresh_system_prompt()
        assert agent.subagents == agent.registry.list_subagents() == ["viewer"]
        assert agent.registry.get_subagent("viewer") is other
        assert agent.subagent_manager.get_config("viewer") is other
        assert (await agent.run("hello", timeout=20)).ok
        assert llm.offered.count("viewer") == 1


async def test_resumed_session_lists_a_re_added_subagent_once(tmp_path):
    folder = tmp_path / "creature"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: host\nsystem_prompt: Host.\ninput: {type: none}\n"
        "tool_format: bracket\nfork_enabled: false\n"
        "subagents: [{name: kept, type: custom, description: From config.}]\n",
        encoding="utf-8",
    )
    path = str(tmp_path / "s.kohakutr")
    store = SessionStore(path)
    store.init_meta(
        session_id="s",
        config_type="agent",
        config_path=str(folder),
        pwd=str(tmp_path),
        agents=["host"],
    )
    agent = await Agent.build(
        folder, llm=_LLM(False), io="headless", pwd=str(tmp_path), subagents=[VIEWER]
    )
    agent.attach_session_store(store)
    async with agent:
        assert (await agent.run("hello", timeout=20)).ok
    store.close()

    llm = _LLM(native=False)
    agent, store = resume_agent(path, llm=llm)
    try:
        async with agent:
            assert agent.subagents == ["kept"]
            agent.add_subagent(VIEWER)
            assert "seen by viewer" in await _call(agent)
            assert (await agent.run("hello", timeout=20)).ok
            assert llm.system.count("- `viewer`") == llm.system.count("- `kept`") == 1
    finally:
        store.close()


@pytest.mark.parametrize(
    ("mode", "tools", "inlined", "explained"),
    [
        ("full", ["glob"], True, True),
        ("standard", ["glob"], False, True),
        ("brief", ["glob", "info"], False, False),
        # Without `info` nothing could be looked up.
        ("brief", ["glob"], False, True),
    ],
)
async def test_as_much_is_said_of_its_tools_as_to_the_creature(
    tmp_path, mode, tools, inlined, explained
):
    heard = []

    class _Hears(_LLM):
        async def chat(self, messages, **kwargs):
            heard.append((self._normalize_messages(messages), kwargs.get("tools")))
            async for chunk in super().chat(messages, **kwargs):
                yield chunk

    looks = SubAgentConfig(name="viewer", description="Looks.", tools=tools)
    config = {"tool_doc_mode": mode}
    agent = _agent(tmp_path, _Hears(True), config=config, subagents=[looks])
    for name in ("glob", "info"):
        agent.registry.register_tool(get_builtin_tool(name))
    async with agent:
        await _call(agent)
    [(messages, schemas)] = [one for one in heard if one[0][-1]["content"] == "look"]
    assert ("## Function Documentation" in messages[0]["content"]) is inlined
    [glob] = [one for one in schemas if one.name == "glob"]
    assert ("description" in glob.parameters["properties"]["pattern"]) is explained


@pytest.mark.parametrize("while_it_runs", [False, True])
async def test_a_tool_turned_off_for_the_creature_is_off_for_its_subagents(
    tmp_path, while_it_runs
):
    ran = []

    @kt_tool
    async def probe() -> str:
        """Look."""
        ran.append("probe")
        agent.set_tool_enabled("probe", False)
        return "seen"

    script = [calling("native", ("probe", {}))] * 2 + ["done"]
    agent = Agent(
        AgentConfig(name="host", tools=[], plugins=[], tool_format="native"),
        llm=(llm := ScriptedLLM(script)),
        tools=[probe],
        subagents=[SubAgentConfig(name="worker", tools=["probe"])],
        pwd=str(tmp_path),
    )
    async with agent:
        if not while_it_runs:
            agent.set_tool_enabled("probe", False)
        await run_of(agent.subagent_manager)
    assert ran == ["probe"] * while_it_runs
    assert ("probe" in llm.tool_log[0]) is while_it_runs
