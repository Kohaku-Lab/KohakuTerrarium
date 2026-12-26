"""What the plugins of a real agent do to a call of the model before it starts."""

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent.turn.pre_dispatch import (
    run_pre_subagent_dispatch,
    run_pre_tool_dispatch,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.tools.dispatch import ToolDispatchBlocked
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.parsing import SubAgentCallEvent, ToolCallEvent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


class _Before(BasePlugin):
    """Does ``act`` with a tool call before it starts."""

    def __init__(self, name, act):
        super().__init__()
        self.name = name
        self.act = act

    async def pre_tool_dispatch(self, event, ctx):
        return self.act(event)


def _agent(tmp_path, *plugins):
    config = AgentConfig(name="host", agent_path=tmp_path)
    return Agent(config, llm=ScriptedLLM([]), plugins=list(plugins))


def _raising(error):
    def act(event):
        raise error

    return act


async def test_a_plugin_that_fails_or_answers_nonsense_stops_no_other(tmp_path):
    agent = _agent(
        tmp_path,
        _Before("flaky", _raising(RuntimeError("boom"))),
        _Before("good", lambda event: ToolCallEvent("bash", {"x": 1}, "")),
        _Before("weird", lambda event: "not a call"),
        _Before("silent", lambda event: None),
    )
    call = await run_pre_tool_dispatch(agent, ToolCallEvent("bash", {}, ""))
    assert call.args == {"x": 1}


async def test_a_veto_names_the_plugin_the_reason_and_the_call(tmp_path):
    guard = _Before("guard", _raising(PluginBlockError("dangerous")))
    call = ToolCallEvent("bash", {"command": "rm", "_tool_call_id": "call_42"}, "")
    with pytest.raises(ToolDispatchBlocked, match="dangerous") as block:
        await run_pre_tool_dispatch(_agent(tmp_path, guard), call)
    assert block.value.plugin_name == "guard"
    assert block.value.event is call


class _Task(BasePlugin):
    name = "task"

    async def pre_subagent_run(self, task, **kwargs):
        return f"{task}, slowly"


@pytest.mark.parametrize("key", ["task", "content"])
async def test_a_changed_task_stays_where_the_model_wrote_it(tmp_path, key):
    agent = _agent(tmp_path, _Task())
    call = SubAgentCallEvent("explore", {key: "look"}, "")
    assert (await run_pre_subagent_dispatch(agent, call)).args == {key: "look, slowly"}


class _ChildPlugin(BasePlugin):
    name = "child"

    async def pre_tool_dispatch(self, event, ctx):
        self.child = ctx.spawn_child_agent({"name": "helper"}, role="check")


async def test_a_hook_before_a_call_may_start_a_child_agent(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    plugin = _ChildPlugin()
    agent = _agent(tmp_path, plugin)
    try:
        agent.attach_session_store(store)
        await run_pre_tool_dispatch(agent, ToolCallEvent("bash", {}, ""))
        assert plugin.child.config.name == "helper"
        events = await store.run(store.get_events, "host")
        (event,) = [e for e in events if e["type"] == "agent_attached"]
        assert event["attached_by"] == "plugin:child"
    finally:
        store.close()
