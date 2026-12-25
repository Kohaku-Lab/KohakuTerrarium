"""Unit tests for :mod:`kohakuterrarium.core.agent.turn.pre_dispatch`."""

import types
from pathlib import Path

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent.turn.pre_dispatch import (
    run_pre_subagent_dispatch,
    run_pre_tool_dispatch,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.tools.dispatch import ToolDispatchBlocked
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.parsing import SubAgentCallEvent, ToolCallEvent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM

# ── stubs ────────────────────────────────────────────────────────


class _StubPluginManager(PluginManager):
    def __init__(self, plugins=None, prehook_result=None, prehook_raise=None):
        super().__init__()
        self._plugins = plugins or [object()]  # truthy default
        self._app = plugins or []
        self._prehook_result = prehook_result
        self._prehook_raise = prehook_raise
        self.prehook_calls: list = []

    def _applicable_plugins(self):
        return list(self._app)

    async def run_pre_hooks(self, hook_name, value, **kwargs):
        self.prehook_calls.append((hook_name, value, kwargs))
        if self._prehook_raise is not None:
            raise self._prehook_raise
        return self._prehook_result if self._prehook_result is not None else value


class _PrePlugin(BasePlugin):
    """Plugin that rewrites the tool args."""

    def __init__(self, name, *, replacement=None, raises=None):
        self.name = name
        self._rep = replacement
        self._raises = raises

    async def pre_tool_dispatch(self, event, ctx):
        if self._raises is not None:
            raise self._raises
        return self._rep


class _NoOpPlugin(BasePlugin):
    def __init__(self):
        self.name = "noop"


def _agent(*, plugins=None, registry_tools=None):
    return types.SimpleNamespace(
        plugins=plugins,
        config=types.SimpleNamespace(name="alice"),
        executor=types.SimpleNamespace(_working_dir=Path(".")),
        llm=types.SimpleNamespace(model="m"),
        registry=types.SimpleNamespace(list_tools=lambda: list(registry_tools or [])),
    )


# ── run_pre_tool_dispatch ────────────────────────────────────────


class TestRunPreToolDispatch:
    async def test_no_plugins_passthrough(self):
        evt = ToolCallEvent(name="bash", args={}, raw="")
        result = await run_pre_tool_dispatch(_agent(plugins=None), evt)
        assert result is evt

    async def test_empty_plugin_manager(self):
        evt = ToolCallEvent(name="bash", args={}, raw="")
        mgr = _StubPluginManager(plugins=[])
        mgr._plugins = []  # falsy → returns evt verbatim
        result = await run_pre_tool_dispatch(_agent(plugins=mgr), evt)
        assert result is evt

    async def test_no_overriding_plugins(self):
        evt = ToolCallEvent(name="bash", args={}, raw="")
        mgr = _StubPluginManager(plugins=[_NoOpPlugin()])
        result = await run_pre_tool_dispatch(_agent(plugins=mgr), evt)
        assert result is evt

    async def test_plugin_rewrites_event(self):
        original = ToolCallEvent(name="bash", args={"command": "ls"}, raw="")
        rewritten = ToolCallEvent(name="bash", args={"command": "ls -la"}, raw="")
        plug = _PrePlugin("rewriter", replacement=rewritten)
        mgr = _StubPluginManager(plugins=[plug])
        a = _agent(plugins=mgr, registry_tools=["bash"])
        result = await run_pre_tool_dispatch(a, original)
        assert result is rewritten

    async def test_a_veto_names_the_plugin_the_reason_and_the_call(self):
        evt = ToolCallEvent(
            name="bash", args={"command": "rm", "_tool_call_id": "call_42"}, raw=""
        )
        plug = _PrePlugin("guard", raises=PluginBlockError("dangerous"))
        a = _agent(plugins=_StubPluginManager(plugins=[plug]), registry_tools=["bash"])
        with pytest.raises(ToolDispatchBlocked, match="dangerous") as block:
            await run_pre_tool_dispatch(a, evt)
        assert block.value.plugin_name == "guard"
        assert block.value.event is evt

    async def test_plugin_exception_skipped(self):
        evt = ToolCallEvent(name="bash", args={}, raw="")
        plug = _PrePlugin("flaky", raises=RuntimeError("boom"))
        ok = _PrePlugin(
            "ok", replacement=ToolCallEvent(name="bash", args={"x": 1}, raw="")
        )
        mgr = _StubPluginManager(plugins=[plug, ok])
        a = _agent(plugins=mgr, registry_tools=["bash"])
        result = await run_pre_tool_dispatch(a, evt)
        # Flaky's exception swallowed; ok still ran.
        assert result.args == {"x": 1}

    async def test_non_event_return_ignored(self):
        evt = ToolCallEvent(name="bash", args={}, raw="")
        plug = _PrePlugin("weird", replacement="not an event")  # bogus type
        mgr = _StubPluginManager(plugins=[plug])
        a = _agent(plugins=mgr, registry_tools=["bash"])
        result = await run_pre_tool_dispatch(a, evt)
        # Bogus return ignored — original event survives.
        assert result is evt

    async def test_rewrite_to_unknown_tool_blocked(self):
        evt = ToolCallEvent(name="bash", args={}, raw="")
        new_evt = ToolCallEvent(name="ghost_tool", args={}, raw="")
        plug = _PrePlugin("renamer", replacement=new_evt)
        mgr = _StubPluginManager(plugins=[plug])
        a = _agent(plugins=mgr, registry_tools=["bash"])  # ghost_tool not present
        with pytest.raises(ToolDispatchBlocked, match="ghost_tool"):
            await run_pre_tool_dispatch(a, evt)

    async def test_none_return_does_not_overwrite_current(self):
        # When plugin returns None, the event is left as-is, so the
        # original passes through.
        evt = ToolCallEvent(name="bash", args={}, raw="")
        plug = _PrePlugin("nop", replacement=None)
        mgr = _StubPluginManager(plugins=[plug])
        a = _agent(plugins=mgr, registry_tools=["bash"])
        result = await run_pre_tool_dispatch(a, evt)
        assert result is evt


# ── run_pre_subagent_dispatch ────────────────────────────────────


class TestRunPreSubagentDispatch:
    async def test_no_plugins_passthrough(self):
        evt = SubAgentCallEvent(name="explore", args={"task": "do it"}, raw="")
        result = await run_pre_subagent_dispatch(_agent(plugins=None), evt)
        assert result is evt

    async def test_empty_plugins_passthrough(self):
        evt = SubAgentCallEvent(name="explore", args={"task": "do it"}, raw="")
        mgr = _StubPluginManager(plugins=[])
        mgr._plugins = []
        result = await run_pre_subagent_dispatch(_agent(plugins=mgr), evt)
        assert result is evt

    async def test_task_unchanged_returns_original(self):
        evt = SubAgentCallEvent(name="explore", args={"task": "do it"}, raw="")
        mgr = _StubPluginManager(prehook_result="do it")  # unchanged
        result = await run_pre_subagent_dispatch(_agent(plugins=mgr), evt)
        assert result is evt

    async def test_task_rewritten(self):
        evt = SubAgentCallEvent(name="explore", args={"task": "old"}, raw="")
        mgr = _StubPluginManager(prehook_result="new task")
        result = await run_pre_subagent_dispatch(_agent(plugins=mgr), evt)
        # New event with updated task.
        assert result is not evt
        assert result.args["task"] == "new task"

    async def test_content_field_rewritten(self):
        evt = SubAgentCallEvent(name="explore", args={"content": "old"}, raw="")
        mgr = _StubPluginManager(prehook_result="new content")
        result = await run_pre_subagent_dispatch(_agent(plugins=mgr), evt)
        # ``task`` not present originally and ``content`` is — rewrite goes to content.
        assert result.args["content"] == "new content"
        assert "task" not in result.args

    async def test_a_veto_is_raised_with_its_reason(self):
        evt = SubAgentCallEvent(name="explore", args={"task": "x"}, raw="")
        mgr = _StubPluginManager(prehook_raise=PluginBlockError("policy violation"))
        with pytest.raises(PluginBlockError, match="policy violation"):
            await run_pre_subagent_dispatch(_agent(plugins=mgr), evt)


class _ChildPlugin(BasePlugin):
    name = "child"

    async def pre_tool_dispatch(self, event, ctx):
        self.child = ctx.spawn_child_agent({"name": "helper"}, role="check")


async def test_a_hook_before_a_call_may_start_a_child_agent(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    plugin = _ChildPlugin()
    config = AgentConfig(name="host", agent_path=tmp_path)
    agent = Agent(config, llm=ScriptedLLM([]), plugins=[plugin])
    try:
        agent.attach_session_store(store)
        await run_pre_tool_dispatch(agent, ToolCallEvent("bash", {}, ""))
        assert plugin.child.config.name == "helper"
        events = await store.run(store.get_events, "host")
        (event,) = [e for e in events if e["type"] == "agent_attached"]
        assert event["attached_by"] == "plugin:child"
    finally:
        store.close()
