"""The options of tools in the modules window of the full-screen terminal."""

import pytest
from textual.app import App
from textual.widgets import (
    DataTable,
    Input,
    Select,
    Switch,
    TabbedContent,
    TextArea,
)

from kohakuterrarium.builtins.tools import ReadTool, WebFetchTool, WebSearchTool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.terminal.textual.widgets.modules_modal import (
    ModuleEditModal,
    ModulesModal,
)
from kohakuterrarium.testing.llm import ScriptedLLM


class _Rules(BasePlugin):
    name = "rules"

    def __init__(self):
        super().__init__()
        self.options = {"profiles": [{"name": "one"}]}

    @classmethod
    def option_schema(cls):
        return {"profiles": {"type": "list", "item_type": "dict", "default": []}}


async def test_a_list_of_objects_is_edited_as_json():
    config = AgentConfig(name="tui-test", system_prompt="plain")
    agent = await Agent.build(config, llm=ScriptedLLM(["ok"]), plugins=[_Rules()])
    app = App()
    async with app.run_test(size=(110, 48)) as pilot:
        await app.push_screen(ModulesModal(agent))
        await pilot.pause()
        app.screen.query_one(TabbedContent).active = "tab-plugin"
        table = app.screen.query_one("#table-plugin", DataTable)
        rows = [str(table.get_row_at(n)) for n in range(table.row_count)]
        table.focus()
        table.move_cursor(row=next(n for n, row in enumerate(rows) if "rules" in row))
        await pilot.press("enter")
        await pilot.pause()
        app.screen.query_one("#f-profiles", TextArea).text = '[{"name": "two"}]'
        await pilot.click("#btn-save")
        await pilot.pause()
    assert agent.plugins.get_plugin("rules").options == {"profiles": [{"name": "two"}]}


async def _edit(app, pilot, name):
    """Open the options of the tool ``name`` from the list."""
    app.screen.query_one(TabbedContent).active = "tab-tool"
    table = app.screen.query_one("#table-tool", DataTable)
    rows = [str(table.get_row_at(n)) for n in range(table.row_count)]
    # a tool without options is not in the list
    assert len(rows) == 2 and not any("'read'" in row for row in rows)
    table.focus()
    table.move_cursor(row=next(n for n, row in enumerate(rows) if name in row))
    await pilot.press("enter")
    await pilot.pause()
    assert isinstance(app.screen, ModuleEditModal)


@pytest.mark.parametrize(
    "name, first, other, more",
    [
        (
            "web_search",
            "duckduckgo",
            "deepseek_api",
            {"need_content": (Switch, True), "localization": (Input, "203.0.113.1")},
        ),
        ("web_fetch", "auto", "deepseek", {}),
    ],
)
async def test_options_are_saved_shown_again_and_left_by_cancel(
    name, first, other, more
):
    save_api_key("deepseek", "test-only-key")
    tools = [WebSearchTool(), WebFetchTool(), ReadTool()]
    config = AgentConfig(name="tui-test", system_prompt="plain")
    agent = await Agent.build(config, llm=ScriptedLLM(["ok"]), tools=tools)
    tool = agent.registry.get_tool(name)
    app = App()
    async with app.run_test(size=(110, 48)) as pilot:
        await app.push_screen(ModulesModal(agent))
        await pilot.pause()
        await _edit(app, pilot, name)
        chosen = {"backend": (Select, other), **more}
        for key, (kind, value) in chosen.items():
            app.screen.query_one(f"#f-{key}", kind).value = value
        await pilot.click("#btn-save")
        await pilot.pause()
        assert isinstance(app.screen, ModulesModal)
        assert {key: getattr(tool, key) for key in chosen} == {
            key: value for key, (_, value) in chosen.items()
        }
        assert agent.tool_options.get(name)["backend"] == other

        await _edit(app, pilot, name)
        for key, (kind, value) in chosen.items():
            assert app.screen.query_one(f"#f-{key}", kind).value == value
        app.screen.query_one("#f-backend", Select).value = first
        await pilot.click("#btn-cancel")
        await pilot.pause()
        assert tool.backend == other
