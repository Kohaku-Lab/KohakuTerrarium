"""``external/host/tools.py``: KT tools and sub-agents run for the harness."""

import pytest

import kohakuterrarium as kt
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.llm.tools.build import build_tool_schemas
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)
from tests.unit.external.conftest import build, events_of

SEEN: list[dict] = []


@kt.tool
def shout(text: str) -> str:
    """Uppercase text."""
    SEEN.append({"text": text})
    return text.upper()


class Plain(ScriptedExternalCreature):
    interfaces = frozenset({"converse"})


class Rewrite(BasePlugin):
    name = "rewrite"

    async def pre_tool_execute(self, args, **kwargs):
        if kwargs.get("tool_name") == "shout":
            return {**args, "text": args["text"] + "!"}
        return None


class Block(BasePlugin):
    name = "block"

    async def pre_tool_execute(self, args, **kwargs):
        raise PluginBlockError("shout is not allowed here")


class DispatchBlock(BasePlugin):
    name = "dispatch_block"

    async def pre_tool_dispatch(self, call, context):
        raise PluginBlockError("vetoed before dispatch")


class HideShout(BasePlugin):
    name = "hide_shout"

    def get_tool_visibility(self, context):
        return ToolVisibility(allowed_tools=frozenset({"read"}))


@pytest.fixture(autouse=True)
def _clear_seen():
    SEEN.clear()


def _with_shout(**kwargs):
    creature, out = build(tools=["read"], **kwargs)
    creature.add_tool(shout)
    return creature, out


class TestCatalog:
    def test_visible_tools_with_schemas(self):
        creature, _ = _with_shout()
        tools = {t.name: t for t in creature.host.tools()}
        assert {"read", "shout"} <= set(tools)
        assert tools["shout"].parameters["properties"]["text"]["type"] == "string"
        assert tools["shout"].description == "Uppercase text."

    def test_background_control_is_not_offered(self):
        creature, _ = build(tools=["bash"])
        [bash] = [t for t in creature.host.tools() if t.name == "bash"]
        assert "command" in bash.parameters["properties"]
        assert "run_in_background" not in bash.parameters["properties"]
        kt_schema = next(
            s for s in build_tool_schemas(creature.registry) if s.name == "bash"
        )
        assert "run_in_background" in kt_schema.parameters["properties"]

    def test_turned_off_and_hidden_tools_are_not_offered(self):
        creature, _ = _with_shout()
        creature.set_tool_enabled("shout", False)
        assert "shout" not in {t.name for t in creature.host.tools()}

        hidden, _ = _with_shout(plugins=[HideShout()])
        assert {t.name for t in hidden.host.tools()} == {"read"}

    def test_undeclared_tools_offers_nothing(self):
        creature, _ = build(Plain, tools=["read"])
        assert creature.host.tools() == [] and creature.host.subagents() == []


class TestExecuteTool:
    async def test_runs_through_the_plugin_chain_and_is_recorded(self, store):
        creature, out = _with_shout(
            turns=[[("tool", "shout", {"text": "hi"})]], plugins=[Rewrite()]
        )
        creature.attach_session_store(store)
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert (result.text, result.is_error) == ("HI!", False)
        assert SEEN == [{"text": "hi!"}]
        assert result.metadata["call_id"] == "c1"
        [start] = out.of("tool_start")
        assert start["tool_name"] == "shout" and start["job_id"] == result.job_id
        events = events_of(store)
        assert [e["name"] for e in events if e["type"] == "tool_call"] == ["shout"]
        [recorded] = [e for e in events if e["type"] == "tool_result"]
        assert recorded["output"] == "HI!"

    async def test_a_blocking_plugin_stops_execution(self):
        creature, out = _with_shout(
            turns=[[("tool", "shout", {"text": "hi"})]], plugins=[Block()]
        )
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert result.is_error and "not allowed" in result.text
        assert SEEN == []
        assert out.of("tool_error")[0]["final_state"] == "error"

    async def test_a_dispatch_veto_never_starts_the_tool(self):
        creature, out = _with_shout(
            turns=[[("tool", "shout", {"text": "hi"})]], plugins=[DispatchBlock()]
        )
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert result.is_error and "vetoed before dispatch" in result.text
        assert SEEN == [] and out.of("tool_start") == []

    async def test_turned_off_and_unknown_tools_answer_with_an_error(self):
        creature, _ = _with_shout(
            turns=[[("tool", "shout", {"text": "a"}), ("tool", "nope", {})]]
        )
        creature.set_tool_enabled("shout", False)
        async with creature:
            await creature.run("x")
        off, unknown = creature.results
        assert off.is_error and "turned off" in off.text
        assert unknown.is_error and "not available" in unknown.text
        assert SEEN == []

    async def test_undeclared_tools_cannot_execute(self):
        creature, _ = build(Plain)
        with pytest.raises(ExternalCreatureUnsupportedError, match="'tools'"):
            await creature.host.execute_tool("read", {})


class TestSubagents:
    def _creature(self, model: str | None):
        creature, out = build(turns=[[("subagent", "helper", "summarize")]])
        config = SubAgentConfig(name="helper", description="Helps.", model=model)
        creature.subagent_manager.register(config)
        creature.registry.register_subagent("helper", config)
        return creature, out

    async def test_a_sub_agent_with_its_own_model_runs(self, kt_home):
        install_backend_package(
            kt_home,
            "p",
            [echo_backend()],
            presets=[{"name": "e", "provider": "echo", "model": "m"}],
        )
        creature, out = self._creature("echo/e")
        assert [t.name for t in creature.host.subagents()] == ["helper"]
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

    async def test_undeclared_subagents_cannot_run(self):
        creature, _ = build(Plain)
        with pytest.raises(ExternalCreatureUnsupportedError, match="'subagents'"):
            await creature.host.run_subagent("helper", "x")

    async def test_context_fork_sub_agents_are_not_offered(self):
        creature, _ = build(turns=[[("subagent", "fork", "continue")]])
        assert "fork" in creature.registry.list_subagents()
        assert "fork" not in {t.name for t in creature.host.subagents()}
        async with creature:
            await creature.run("x")
        [result] = creature.results
        assert result.is_error and "not available" in result.text
