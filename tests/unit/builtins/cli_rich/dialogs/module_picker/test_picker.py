"""The tools in the module picker of the inline terminal: options, origin, on and off."""

import pytest

import kohakuterrarium as kt
from kohakuterrarium.builtins.cli_rich.dialogs.module_picker.picker import ModulePicker
from kohakuterrarium.builtins.tools import WebFetchTool, WebSearchTool
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.tool.origin import ToolOrigin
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


@pytest.fixture
async def agent(tmp_path):
    config = AgentConfig(
        name="picker_agent",
        system_prompt="Test.",
        include_hints_in_prompt=False,
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )
    tools = [_Probe("info"), WebSearchTool(), WebFetchTool()]
    agent = await kt.Agent.build(config, llm=ScriptedLLM(["ok"]), tools=tools)
    agent.add_tool(_Probe("lab_query"), origin=ToolOrigin("mcp", "sandbox-lab"))
    agent.add_tool(_Probe("hosted", native=True))
    return agent


@pytest.fixture
def picker(agent):
    picker = ModulePicker(lambda: agent)
    picker.open()
    return picker


class _Rules(BasePlugin):
    name = "rules"

    def __init__(self):
        super().__init__()
        self.options = {"profiles": [{"name": "one"}]}

    @classmethod
    def option_schema(cls):
        return {"profiles": {"type": "list", "item_type": "dict", "default": []}}


def test_a_list_of_objects_is_edited_as_json(agent, picker):
    agent.plugins.register(_Rules())
    picker.open(edit_target="plugin/rules")
    for _ in range(99):
        picker.handle_key("backspace")
    picker.handle_text('[{"name": "two"}]')
    picker.handle_key("enter")
    assert picker.mode == "list"
    assert agent.plugins.get_plugin("rules").options == {"profiles": [{"name": "two"}]}


def _select(picker, kind, name):
    picker.active_type = kind
    names = [module.name for module in picker._entries_by_type[kind]]
    picker._cursor[kind] = names.index(name)


@pytest.mark.parametrize(
    "name, backend", [("web_search", "deepseek_api"), ("web_fetch", "deepseek")]
)
def test_an_option_is_saved_by_enter_and_kept_by_escape(agent, picker, name, backend):
    picker.open(edit_target=f"tool/{name}")
    field = picker._form.fields[0]
    # without its key it is named with the reason, and cannot be chosen
    assert backend not in field.options and "key" in field.unavailable[backend]

    save_api_key("deepseek", "test-only-key")
    picker.open(edit_target=f"tool/{name}")
    field = picker._form.fields[0]
    for _ in range(field.options.index(backend) - field.options.index(field.value)):
        picker.handle_key("right")
    for _ in picker._form.fields[:]:
        picker.handle_key("enter")
    assert picker.mode == "list"
    assert agent.registry.get_tool(name).backend == backend
    assert agent.tool_options.get(name)["backend"] == backend

    picker.open(edit_target=f"tool/{name}")
    assert picker._form.fields[0].value == backend
    picker.handle_key("right")
    picker.handle_key("escape")
    assert agent.registry.get_tool(name).backend == backend


def test_a_tool_is_turned_off_and_on_with_t(agent, picker):
    _select(picker, "tool", "lab_query")
    assert "mcp:sandbox-lab" in picker.render(120)
    picker.handle_text("t")
    assert agent.disabled_tools == {"lab_query"}
    assert "'lab_query' turned off" in picker._flash
    rows = {module.name: module for module in picker._entries_by_type["tool"]}
    assert (rows["lab_query"].enabled, rows["info"].enabled) == (False, True)
    _select(picker, "tool", "lab_query")
    picker.handle_text("t")
    assert agent.disabled_tools == set()

    _select(picker, "native_tool", "hosted")
    picker.handle_text("t")
    _select(picker, "tool", "info")
    picker.handle_text("t")
    assert agent.disabled_tools == {"hosted", "info"}
    assert "'info' turned off" in picker._flash and "Warning:" in picker._flash

    # one that went away meanwhile
    _select(picker, "tool", "lab_query")
    agent.registry.unregister_tool("lab_query")
    picker.handle_text("t")
    assert "Unknown tool" in picker._flash
