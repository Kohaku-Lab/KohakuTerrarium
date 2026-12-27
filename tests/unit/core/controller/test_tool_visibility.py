"""What a request offers the model: every restriction counts, each time anew."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.controller.controller import Controller, ControllerConfig
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import BasePlugin, ToolVisibility
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.creatures.asked import asked


class _Tool(BaseTool):
    tool_name = "plain"
    description = "A tool."
    execution_mode = ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ok")


class _AtProvider(_Tool):
    tool_name = "native"
    is_provider_native = True


class _Drawn(_Tool):
    tool_name = "canvas"
    requires_renderers = frozenset({"kt.app"})


class _Restricting(BasePlugin):
    name = "restricting"

    def __init__(self, **restriction):
        super().__init__()
        self.restriction = ToolVisibility(
            **{key: frozenset(names) for key, names in restriction.items()}
        )

    def get_tool_visibility(self, context):
        return self.restriction


@pytest.mark.parametrize(
    "restriction, renderers, offered, at_provider",
    [
        (
            {"allowed_tools": ["plain"], "allowed_subagents": ["worker"]},
            {},
            ["plain", "worker"],
            [],
        ),
        ({"allowed_tools": ["plain"], "allowed_subagents": []}, {}, ["plain"], []),
        ({"allowed_tools": ["plain"]}, {"kt.app": 1}, ["plain", "worker"], []),
        ({"hidden_tools": ["native"]}, {}, ["plain", "worker"], []),
        ({"hidden_tools": ["plain"]}, {}, ["worker"], ["native"]),
        ({}, {"kt.app": 1}, ["plain", "canvas", "worker"], ["native"]),
    ],
)
async def test_a_request_offers_what_plugins_and_displays_leave(
    restriction, renderers, offered, at_provider
):
    registry = Registry()
    for tool in (_Tool(), _AtProvider(), _Drawn()):
        registry.register_tool(tool)
    registry.register_subagent("worker", SimpleNamespace(description="Worker."))
    llm = ScriptedLLM(["one", "two"])
    controller = Controller(llm, ControllerConfig(tool_format="native"), None, registry)
    drawn = {}
    controller.shown_on = SimpleNamespace(ui_renderers=lambda: drawn)

    await asked(controller, create_user_input_event("first"))
    assert llm.tool_log[-1] == ["plain", "worker"]
    assert [tool.tool_name for tool in controller.sent_native] == ["native"]

    controller.plugins = PluginManager()
    controller.plugins.register(_Restricting(**restriction))
    drawn.update(renderers)
    await asked(controller, create_user_input_event("second"))
    assert llm.tool_log[-1] == offered
    assert [tool.tool_name for tool in controller.sent_native] == at_provider
