"""Unit tests for :mod:`kohakuterrarium.core.agent.tools.enablement`.

A turned-off tool leaves the system prompt and the native schemas at once, stays
off when it is registered again or restored, and comes back when turned on.
"""

import json

import pytest

import kohakuterrarium as kt
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.plugin.base import BasePlugin, ToolVisibility
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


class _Probe(BaseTool):
    def __init__(self, name="probe"):
        super().__init__()
        self._name = name

    @property
    def tool_name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return f"Probe tool {self._name}."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self):
        return {"type": "object", "properties": {}}

    async def _execute(self, args, **kwargs):
        return ToolResult(output="PROBE-RAN")


class _OnlyProbe(BasePlugin):
    name = "only_probe"

    def get_tool_visibility(self, context):
        return ToolVisibility(allowed_tools=frozenset({"probe"}))


def _cfg(tmp_path, tool_format="bracket"):
    return AgentConfig(
        name="switch_agent",
        system_prompt="You are a test agent.",
        include_hints_in_prompt=False,
        tool_format=tool_format,
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        plugins=[
            {"name": "ui.apps", "enabled": False},
            {"name": "ui.declarative", "enabled": False},
        ],
    )


async def _agent(tmp_path, *, tool_format="bracket"):
    return await kt.Agent.build(
        _cfg(tmp_path, tool_format),
        llm=ScriptedLLM(["ok"]),
        tools=[_Probe(), _Probe("other")],
        pwd=str(tmp_path),
    )


def _split_prompt(agent):
    """The system prompt as (everything else, the turned-off tools block)."""
    prompt = agent.get_system_prompt()
    head, marker, rest = prompt.partition("## Tools turned off")
    if not marker:
        return prompt, ""
    block, sep, tail = rest.partition("\n## ")
    return head + sep + tail, block


def _native_names(agent):
    return {schema.name for schema in agent.controller._get_native_tool_schemas()}


class TestCatalog:
    async def test_turned_off_tool_leaves_the_prompt_and_returns(self, tmp_path):
        agent = await _agent(tmp_path)
        assert "`probe`" in agent.get_system_prompt()

        assert agent.set_tool_enabled("probe", False) is True
        catalog, turned_off = _split_prompt(agent)
        assert "`probe`" not in catalog and "`other`" in catalog
        assert "`probe`" in turned_off and "`other`" not in turned_off
        assert agent.is_tool_enabled("probe") is False
        assert agent.disabled_tools == frozenset({"probe"})

        assert agent.set_tool_enabled("probe", True) is True
        assert _split_prompt(agent)[1] == ""
        assert "`probe`" in agent.get_system_prompt()
        assert agent.disabled_tools == frozenset()

    async def test_plugin_visibility_and_off_intersect(self, tmp_path):
        agent = await _agent(tmp_path, tool_format="native")
        await agent.add_plugin(_OnlyProbe())
        assert _native_names(agent) & {"probe", "other"} == {"probe"}
        agent.set_tool_enabled("probe", False)
        assert _native_names(agent) & {"probe", "other"} == set()

    async def test_unknown_tool_raises_not_found(self, tmp_path):
        agent = await _agent(tmp_path)
        with pytest.raises(NotFoundError, match="Unknown tool: 'ghost'"):
            agent.set_tool_enabled("ghost", False)
        assert agent.disabled_tools == frozenset()

    async def test_readded_tool_stays_off_and_takes_the_new_origin(self, tmp_path):
        agent = await _agent(tmp_path)
        agent.set_tool_enabled("probe", False)
        agent.add_tool(_Probe(), origin=ToolOrigin("mcp", "lab"))
        assert agent.is_tool_enabled("probe") is False
        assert agent.registry.get_origin("probe").label == "mcp:lab"
        catalog, turned_off = _split_prompt(agent)
        assert "`probe`" not in catalog and "`probe`" in turned_off


class TestPersistence:

    async def test_attach_saves_a_switch_made_before_the_store(self, tmp_path):
        agent = await _agent(tmp_path)
        agent.set_tool_enabled("other", False)
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            agent.attach_session_store(store)
            assert json.loads(store.state["switch_agent:disabled_tools"]) == ["other"]
        finally:
            store.close(update_status=False)

    async def test_a_merged_tool_saved_as_off_keeps_the_tool_it_is_now_off(
        self, tmp_path
    ):
        agent = await _agent(tmp_path)
        agent.restore_disabled_tools(["group_kill_node", "group_stop_node"])
        assert agent.disabled_tools == frozenset({"group_control_node"})
        agent.restore_disabled_tools(["canvas_image", "probe"])
        assert agent.disabled_tools == frozenset({"probe"}), "pages were not off"
        agent.restore_disabled_tools(["show_app"])
        assert agent.disabled_tools == frozenset({"canvas"})

    async def test_restore_replaces_the_off_set_and_refreshes_the_prompt(
        self, tmp_path
    ):
        agent = await _agent(tmp_path)
        agent.set_tool_enabled("other", False)
        agent.restore_disabled_tools(["probe", "not_yet_registered"])
        assert agent.disabled_tools == frozenset({"probe", "not_yet_registered"})
        catalog, turned_off = _split_prompt(agent)
        assert "`probe`" not in catalog and "`other`" in catalog
        assert "`probe`" in turned_off and "not_yet_registered" not in turned_off
        agent.add_tool(_Probe("not_yet_registered"))
        assert agent.is_tool_enabled("not_yet_registered") is False
