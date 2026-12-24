"""``/module``: the list of the tools, turning one off and on, and its options."""

import pytest

import kohakuterrarium as kt
from kohakuterrarium.builtins.user_commands import get_builtin_user_command
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    ToolConfigItem,
)
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.testing.llm import ScriptedLLM


class _Probe(BaseTool):
    description = "A tool"
    execution_mode = ExecutionMode.DIRECT

    def __init__(self, name, native=False):
        super().__init__()
        self.name = name
        self.is_provider_native = native

    @property
    def tool_name(self):
        return self.name

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ran")


class _Search(_Probe):
    def runtime_option_schema(self):
        return {
            "backend": {
                "type": "enum",
                "values": ["duckduckgo", "brave", "deepseek"],
                "default": "duckduckgo",
                "disabled_values": {"deepseek": "configure key"},
            }
        }


@pytest.fixture
async def agent(tmp_path):
    config = AgentConfig(
        name="mod_agent",
        system_prompt="Test.",
        include_hints_in_prompt=False,
        tool_format="bracket",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        tools=[ToolConfigItem(name="read")],
    )
    tools = [_Probe("probe"), _Probe("info"), _Search("finder")]
    agent = await kt.Agent.build(config, llm=ScriptedLLM(["ok"]), tools=tools)
    agent.add_tool(_Probe("lab_query"), origin=ToolOrigin("mcp", "sandbox-lab"))
    agent.add_tool(_Probe("hosted_search", native=True))
    return agent


async def _run(agent, args):
    command = get_builtin_user_command("module")
    result = await command.execute(args, UserCommandContext(agent=agent))
    return result.error or result.output


async def test_the_list_shows_every_tool_with_its_origin_and_state(agent):
    agent.set_tool_enabled("probe", False)
    out = await _run(agent, "")
    tools = out.split("\nTools\n", 1)[1].split("\n\n", 1)[0]
    rows = {line.split()[1]: line.lstrip() for line in tools.splitlines()}
    assert rows["read"].startswith("●") and "builtin" in rows["read"]
    assert rows["probe"].startswith("○") and "runtime" in rows["probe"]
    assert "mcp:sandbox-lab" in rows["lab_query"]
    assert "Native tools" in out and "hosted_search" in out
    shown = (await _run(agent, "show lab_query")).splitlines()
    assert shown[0] == "tool/lab_query  [enabled]"


async def test_a_tool_is_turned_off_and_on(agent):
    assert await _run(agent, "disable probe") == "Tool 'probe' turned off."
    assert agent.disabled_tools == {"probe"}
    listed, _, off = agent.get_system_prompt().partition("## Tools turned off")
    assert "`probe`" not in listed and "`probe`" in off.split("\n## ", 1)[0]
    assert await _run(agent, "enable probe") == "Tool 'probe' turned on."
    assert "## Tools turned off" not in agent.get_system_prompt()
    await _run(agent, "toggle tool/probe")
    await _run(agent, "disable native_tool/hosted_search")
    assert agent.disabled_tools == {"probe", "hosted_search"}
    assert await _run(agent, "disable ghost") == "Module not found: 'ghost'"
    # one that the framework itself needs says what is lost
    assert "'info' is a framework tool" in await _run(agent, "disable info")


async def test_an_option_is_set_and_goes_back(agent):
    assert "deepseek — configure key" in await _run(agent, "show finder")
    assert await _run(agent, "set finder backend deepseek") == "configure key"
    await _run(agent, "set finder backend brave")
    assert agent.tool_options.get("finder")["backend"] == "brave"
    await _run(agent, "reset finder")
    assert agent.tool_options.get("finder").get("backend") != "brave"
