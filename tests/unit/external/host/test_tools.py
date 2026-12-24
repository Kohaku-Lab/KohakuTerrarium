"""``external/host/tools.py``: KT tools and sub-agents run for the harness."""

import pytest

import kohakuterrarium as kt
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    ToolVisibility,
)
from kohakuterrarium.modules.subagent.config import SubAgentConfig

from tests.unit._fakes.package_backend import kt_home  # noqa: F401
from tests.unit.external.conftest import Plain, build, events_of, install_echo


class Rewrite(BasePlugin):
    name = "rewrite"

    async def pre_tool_execute(self, args, **kwargs):
        return {**args, "text": args["text"] + "!"}


class Block(BasePlugin):
    name = "block"

    async def pre_tool_execute(self, args, **kwargs):
        raise PluginBlockError("vetoed by a plugin")


class DispatchBlock(BasePlugin):
    name = "dispatch_block"

    async def pre_tool_dispatch(self, call, context):
        raise PluginBlockError("vetoed by a plugin")


class HideShout(BasePlugin):
    name = "hide_shout"

    def get_tool_visibility(self, context):
        return ToolVisibility(allowed_tools=frozenset({"read"}))


@pytest.fixture
def shouting():
    """Build a creature with ``shout``; its ``shouted`` lists what the tool ran on."""

    def make(*turn, **kwargs):
        shouted = []

        @kt.tool
        def shout(text: str) -> str:
            """Uppercase text."""
            shouted.append(text)
            return text.upper()

        creature, out = build(tools=["read"], turns=[list(turn)], **kwargs)
        creature.add_tool(shout)
        creature.shouted = shouted
        return creature, out

    return make


def _names(tools):
    return {tool.name for tool in tools}


class TestCatalog:
    def test_visible_tools_with_schemas(self, shouting):
        creature, _ = shouting()
        tools = {t.name: t for t in creature.host.tools()}
        assert "read" in tools
        assert tools["shout"].parameters["properties"]["text"]["type"] == "string"
        assert tools["shout"].description == "Uppercase text."

    def test_background_control_is_not_offered(self):
        creature, _ = build(tools=["bash"])
        [bash] = [t for t in creature.host.tools() if t.name == "bash"]
        assert "command" in bash.parameters["properties"]
        assert "run_in_background" not in bash.parameters["properties"]

    def test_turned_off_and_hidden_tools_are_not_offered(self, shouting):
        creature, _ = shouting()
        creature.set_tool_enabled("shout", False)
        assert "shout" not in _names(creature.host.tools())
        hidden, _ = shouting(plugins=[HideShout()])
        assert _names(hidden.host.tools()) == {"read"}


class TestExecuteTool:
    async def test_runs_through_the_plugin_chain_and_is_recorded(self, store, shouting):
        creature, out = shouting(("tool", "shout", {"text": "hi"}), plugins=[Rewrite()])
        creature.attach_session_store(store)
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert (result.text, result.is_error) == ("HI!", False)
        assert creature.shouted == ["hi!"] and result.metadata["call_id"] == "c1"
        [start] = out.of("tool_start")
        assert start["tool_name"] == "shout" and start["job_id"] == result.job_id
        call, recorded = events_of(store, "tool_call", "tool_result")
        assert call["name"] == "shout" and recorded["output"] == "HI!"

    @pytest.mark.parametrize(
        "plugin, shown",
        [(Block, ["tool_start", "tool_error"]), (DispatchBlock, [])],
        ids=["before execution", "before dispatch"],
    )
    async def test_a_blocking_plugin_stops_execution(self, shouting, plugin, shown):
        creature, out = shouting(("tool", "shout", {"text": "hi"}), plugins=[plugin()])
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert result.is_error and "vetoed by a plugin" in result.text
        assert creature.shouted == []
        assert [t for t, _ in out.meta if t.startswith("tool_")] == shown

    async def test_turned_off_and_unknown_tools_answer_with_an_error(self, shouting):
        creature, _ = shouting(("tool", "shout", {"text": "a"}), ("tool", "nope", {}))
        creature.set_tool_enabled("shout", False)
        async with creature:
            await creature.run("x")
        off, unknown = creature.results
        assert off.is_error and "turned off" in off.text
        assert unknown.is_error and "not available" in unknown.text
        assert creature.shouted == []


class TestSubagents:
    def _creature(self, model: str | None):
        creature, out = build(turns=[[("subagent", "helper", "summarize")]])
        config = SubAgentConfig(name="helper", description="Helps.", model=model)
        creature.subagent_manager.register(config)
        creature.registry.register_subagent("helper", config)
        return creature, out

    async def test_a_sub_agent_with_its_own_model_runs(self, kt_home):
        install_echo(kt_home)
        creature, out = self._creature("echo/e")
        assert _names(creature.host.subagents()) == {"helper"}
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert not result.is_error and result.text == "OK"
        assert out.of("subagent_start")[0]["subagent"] == "helper"
        assert out.of("subagent_done")

    async def test_a_sub_agent_inheriting_the_model_fails_clearly(self):
        creature, _ = self._creature(None)
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert result.is_error and "external harness" in result.text

    async def test_context_fork_sub_agents_are_not_offered(self):
        creature, _ = build(turns=[[("subagent", "fork", "continue")]])
        assert "fork" in creature.registry.list_subagents()
        assert "fork" not in _names(creature.host.subagents())
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert result.is_error and "not available" in result.text


async def test_undeclared_tools_and_sub_agents_are_neither_offered_nor_run():
    creature, _ = build(Plain, tools=["read"])
    assert creature.host.tools() == [] and creature.host.subagents() == []
    with pytest.raises(ExternalCreatureUnsupportedError, match="'tools'"):
        await creature.host.execute_tool("read", {})
    with pytest.raises(ExternalCreatureUnsupportedError, match="'subagents'"):
        await creature.host.run_subagent("helper", "x")
