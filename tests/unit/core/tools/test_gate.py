"""Unit tests for :mod:`kohakuterrarium.core.tools.gate`.

The catalog is plugin visibility intersected with renderer availability. A
tool requiring a renderer is hidden while no attached output reports it and
visible once one does; sub-agent restrictions pass through untouched.
"""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.gate import (
    enabled_visibility,
    tool_available,
    visible_catalog,
    visible_subagent_names,
    visible_tool_names,
)
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.plugin.tool_visibility import merge_visibility
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult


def _tool(name, renderers=()):
    class _T(BaseTool):
        requires_renderers = frozenset(renderers)

        @property
        def tool_name(self):
            return name

        @property
        def description(self):
            return name

        @property
        def execution_mode(self):
            return ExecutionMode.DIRECT

        async def _execute(self, args, **kwargs):
            return ToolResult(output="")

    return _T()


def _registry():
    reg = Registry()
    reg.register_tool(_tool("read"))
    reg.register_tool(_tool("canvas", {"kt.app"}))
    reg.register_tool(_tool("show_chart", {"kt.ui"}))
    reg.register_subagent("explore", SimpleNamespace(description="x"))
    return reg


class _Router:
    def __init__(self, renderers):
        self.renderers = renderers

    def ui_renderers(self):
        return self.renderers


class _Plugins:
    def __init__(self, visibility):
        self.visibility = visibility
        self.contexts = []

    def collect_tool_visibility(self, context=None):
        self.contexts.append(context)
        return self.visibility


@pytest.mark.parametrize(
    ("needs", "attached", "available"),
    [
        ({"kt.app"}, {}, False),
        ({"kt.app"}, {"kt.ui": 1}, False),
        ({"kt.app"}, {"kt.app": 1}, True),
        ({"kt.app", "kt.ui"}, {"kt.app": 1}, False),
        ({"kt.app", "kt.ui"}, {"kt.app": 1, "kt.ui": 1}, True),
    ],
)
def test_a_tool_needs_every_renderer_it_names(needs, attached, available):
    assert tool_available(_tool("canvas", needs), attached) is available


class TestVisibleCatalog:
    def test_hidden_tools_survive_the_merge_and_hide_the_name(self):
        plugin = ToolVisibility(hidden_tools=frozenset({"read"}))
        got = visible_catalog(_registry(), _Plugins(plugin), _Router({"kt.app": 1}))
        assert got.hidden_tools == frozenset({"read"})
        assert got.allowed_tools == frozenset({"read", "canvas"})
        assert visible_tool_names(_registry(), got) == ["canvas"]
        merged = merge_visibility(
            ToolVisibility(hidden_tools=frozenset({"a"})),
            ToolVisibility(hidden_tools=frozenset({"b"})),
        )
        assert merged.hidden_tools == frozenset({"a", "b"})
        assert merged.allowed_tools is None

    def test_plugin_visibility_alone_when_no_tool_is_gated(self):
        plugin = ToolVisibility(allowed_tools=frozenset({"read"}))
        reg = _registry()
        got = visible_catalog(reg, _Plugins(plugin), _Router({"kt.app": 1, "kt.ui": 1}))
        assert got is plugin

    def test_plugin_and_renderer_restrictions_intersect(self):
        plugin = ToolVisibility(
            allowed_tools=frozenset({"read", "canvas"}),
            allowed_subagents=frozenset(),
        )
        got = visible_catalog(_registry(), _Plugins(plugin), _Router({}))
        assert got.allowed_tools == frozenset({"read"})
        assert got.allowed_subagents == frozenset()

    def test_no_plugins_and_no_router_hides_gated_tools(self):
        got = visible_catalog(_registry())
        assert got.allowed_tools == frozenset({"read"})
        assert got.allowed_subagents is None

    def test_context_is_passed_only_when_given(self):
        plugins = _Plugins(None)
        visible_catalog(_registry(), plugins, _Router({}))
        visible_catalog(_registry(), plugins, _Router({}), context="ctx")
        assert plugins.contexts == [None, "ctx"]


class TestTurnedOffTools:

    def test_unregistered_off_name_restricts_nothing(self):
        reg = _registry()
        reg.set_tool_enabled("gone", False)
        assert enabled_visibility(reg) is None

    def test_catalog_intersects_plugin_renderer_and_off(self):
        reg = _registry()
        reg.register_tool(_tool("grep"))
        reg.set_tool_enabled("grep", False)
        plugin = ToolVisibility(allowed_tools=frozenset({"read", "grep", "canvas"}))
        got = visible_catalog(reg, _Plugins(plugin), _Router({}))
        assert got.allowed_tools == frozenset({"read"})

    def test_off_tool_hidden_without_plugins_or_renderer_gates(self):
        reg = _registry()
        reg.set_tool_enabled("read", False)
        got = visible_catalog(reg, None, _Router({"kt.app": 1, "kt.ui": 1}))
        assert visible_tool_names(reg, got) == ["canvas", "show_chart"]
        assert got.allowed_subagents is None


class TestNameFilters:

    def test_restricted_catalog_keeps_registry_order(self):
        reg = _registry()
        visibility = ToolVisibility(
            allowed_tools=frozenset({"show_chart", "read"}),
            allowed_subagents=frozenset(),
        )
        assert visible_tool_names(reg, visibility) == ["read", "show_chart"]
        assert visible_subagent_names(reg, visibility) == []
