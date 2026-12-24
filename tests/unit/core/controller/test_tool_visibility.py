"""Unit tests for tool-visibility filtering in :mod:`kohakuterrarium.core.controller.controller`.

Behavior-first: plugin contributions restrict native tool schemas by
category (tools vs sub-agents), provider-native tools obey the tool
restriction, a missing manager leaves the catalog untouched, and a tool
requiring a renderer appears only while the output router reports it.
"""

from types import SimpleNamespace

from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult


class _PlainTool(BaseTool):
    @property
    def tool_name(self) -> str:
        return "plain"

    @property
    def description(self) -> str:
        return "Plain tool."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ok")


class _NativeTool(_PlainTool):
    is_provider_native = True

    @property
    def tool_name(self) -> str:
        return "native"

    @property
    def description(self) -> str:
        return "Provider-native tool."


class _VisibilityManager:
    def __init__(self, visibility):
        self._visibility = visibility

    def collect_tool_visibility(self):
        return self._visibility


def _make_controller():
    registry = Registry()
    registry.register_tool(_PlainTool())
    registry.register_tool(_NativeTool())
    registry.register_subagent("worker", SimpleNamespace(description="Worker."))
    controller = Controller(llm=object(), registry=registry)
    return controller, registry


class TestControllerVisibility:
    def test_native_schemas_filtered_by_category(self):
        controller, _registry = _make_controller()
        controller.plugins = _VisibilityManager(
            ToolVisibility(
                allowed_tools=frozenset({"plain"}),
                allowed_subagents=frozenset({"worker"}),
            )
        )
        names = [schema.name for schema in controller._get_native_tool_schemas()]
        assert names == ["plain", "worker"]

    def test_empty_subagent_restriction_hides_subagents(self):
        controller, _registry = _make_controller()
        controller.plugins = _VisibilityManager(
            ToolVisibility(
                allowed_tools=frozenset({"plain"}),
                allowed_subagents=frozenset(),
            )
        )
        names = [schema.name for schema in controller._get_native_tool_schemas()]
        assert names == ["plain"]

    def test_provider_native_tools_obey_tool_restriction(self):
        controller, _registry = _make_controller()
        controller.plugins = _VisibilityManager(
            ToolVisibility(allowed_tools=frozenset({"plain"}))
        )
        assert [
            tool.tool_name for tool in controller._get_provider_native_tools()
        ] == []

    def test_hidden_tools_filter_schemas_and_provider_native_tools(self):
        controller, _registry = _make_controller()
        controller.plugins = _VisibilityManager(
            ToolVisibility(hidden_tools=frozenset({"native"}))
        )
        names = [schema.name for schema in controller._get_native_tool_schemas()]
        assert "plain" in names and "worker" in names and "native" not in names
        assert controller._get_provider_native_tools() == []
        controller.plugins = _VisibilityManager(
            ToolVisibility(hidden_tools=frozenset({"plain"}))
        )
        assert [tool.tool_name for tool in controller._get_provider_native_tools()] == [
            "native"
        ]


class _AppTool(_PlainTool):
    requires_renderers = frozenset({"kt.app"})

    @property
    def tool_name(self) -> str:
        return "canvas"


class _Router:
    def __init__(self, renderers):
        self.renderers = renderers

    def ui_renderers(self):
        return dict(self.renderers)


class TestRendererGate:
    def _controller(self, renderers):
        controller, registry = _make_controller()
        registry.register_tool(_AppTool())
        controller.output_router = _Router(renderers)
        return controller

    def test_gated_tool_present_with_its_renderer(self):
        controller = self._controller({"kt.app": 1})
        names = [schema.name for schema in controller._get_native_tool_schemas()]
        assert names == ["plain", "canvas", "worker"]

    def test_gate_follows_the_router_per_request(self):
        controller = self._controller({})
        assert "canvas" not in [s.name for s in controller._get_native_tool_schemas()]
        controller.output_router.renderers = {"kt.app": 1}
        assert "canvas" in [s.name for s in controller._get_native_tool_schemas()]

    def test_gate_and_plugin_restriction_intersect(self):
        controller = self._controller({"kt.app": 1})
        controller.plugins = _VisibilityManager(
            ToolVisibility(allowed_tools=frozenset({"plain"}))
        )
        names = [schema.name for schema in controller._get_native_tool_schemas()]
        assert names == ["plain", "worker"]
