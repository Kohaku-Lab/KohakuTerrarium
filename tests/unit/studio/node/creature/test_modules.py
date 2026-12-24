"""The plugins and tools of a running creature: what can be set, and what stays off."""

import contextlib

import pytest

from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    ToolConfigItem,
)
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.studio.node.creature import modules
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


class _Hosted(BaseTool):
    """A tool that the provider runs itself."""

    is_provider_native = True
    tool_name = "hosted"
    description = "hosted"
    execution_mode = ExecutionMode.DIRECT

    @classmethod
    def provider_native_option_schema(cls):
        return {"size": {"type": "string"}}

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ran")


@contextlib.asynccontextmanager
async def _creature(tmp_path):
    config = AgentConfig(
        name="rex",
        system_prompt="Test.",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        plugins=[{"name": "budget"}],
        tools=[ToolConfigItem(name="bash"), ToolConfigItem(name="web_search")],
    )
    async with Terrarium() as engine:
        rex = await engine.add_creature(config)
        rex.agent.add_tool(_Hosted())
        yield rex.agent, (LocalTerrariumService(engine), rex.graph_id, rex.creature_id)


async def test_the_list_names_each_module_once_with_its_kind(tmp_path):
    async with _creature(tmp_path) as (_, where):
        rows = modules.list_modules(*where)
        kinds = {row["name"]: row["type"] for row in rows}
        assert (kinds["budget"], kinds["bash"], kinds["hosted"]) == (
            "plugin",
            "tool",
            "native_tool",
        )
        assert len({(row["type"], row["name"]) for row in rows}) == len(rows)
        [hosted] = [row for row in rows if row["name"] == "hosted"]
        assert (hosted["schema"], hosted["enabled"]) == (
            {"size": {"type": "string"}},
            True,
        )


@pytest.mark.parametrize(
    "kind, name, values",
    [
        ("plugin", "budget", {"turn_budget": {"soft": 3, "hard": 5}}),
        ("tool", "web_search", {"fallback": "duckduckgo"}),
        ("native_tool", "hosted", {"size": "256"}),
    ],
)
async def test_what_is_set_is_what_is_read(tmp_path, kind, name, values):
    async with _creature(tmp_path) as (_, where):
        modules.set_module_options(*where, kind, name, values)
        options = modules.get_module_options(*where, kind, name)["options"]
        assert {key: options[key] for key in values} == values


async def test_a_module_is_turned_off_and_on(tmp_path):
    async with _creature(tmp_path) as (agent, where):
        for kind, name, is_on in [
            ("plugin", "budget", agent.plugins.is_enabled),
            ("tool", "bash", agent.is_tool_enabled),
            ("native_tool", "hosted", agent.is_tool_enabled),
        ]:
            for now in (False, True):
                told = await modules.toggle_module(*where, kind, name)
                assert (told["enabled"], is_on(name)) == (now, now)


@pytest.mark.parametrize(
    "kind, name, error",
    [
        ("tool", "hosted", KeyError),
        ("native_tool", "bash", KeyError),
        ("plugin", "no-such", KeyError),
        ("spaceship", "bash", ValueError),
    ],
)
async def test_what_is_not_there_is_not_told_as_done(tmp_path, kind, name, error):
    async with _creature(tmp_path) as (agent, where):
        with pytest.raises(error):
            await modules.toggle_module(*where, kind, name)
        with pytest.raises(error):
            modules.get_module_options(*where, kind, name)
        assert agent.disabled_tools == frozenset()
