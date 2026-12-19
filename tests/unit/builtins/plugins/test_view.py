"""Unit tests for the ``ui.view`` builtin plugin."""

import pytest

import kohakuterrarium as kt
from kohakuterrarium.builtins.plugin_catalog import is_default_on, lookup_plugin
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.tools.gate import visible_tool_names
from kohakuterrarium.llm.tools.build import build_tool_schemas
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.builtins.plugins.view.plugin import ViewPlugin
from kohakuterrarium.builtins.tools.view.adjust import AdjustViewTool


class _Client(OutputRecorder):
    """An attached output reporting a renderer map, like a web client after hello."""

    def __init__(self, renderers):
        super().__init__()
        self.renderers = dict(renderers)

    def ui_renderers(self):
        return dict(self.renderers)

    async def on_widget(self, event):
        return None


def _cfg(tmp_path, plugins=None):
    return AgentConfig(
        name="view_agent",
        system_prompt="You are a test agent.",
        include_hints_in_prompt=False,
        tool_format="bracket",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        plugins=plugins or [],
    )


def _visible(agent):
    return visible_tool_names(agent.registry, agent._visible_catalog())


def test_catalog_lists_ui_view_off_by_default():
    assert lookup_plugin("ui.view") == {
        "module": "kohakuterrarium.builtins.plugins.view.plugin",
        "class": "ViewPlugin",
    }
    assert is_default_on("ui.view") is False


def test_contributes_one_adjust_view_tool_with_the_timeout():
    plugin = ViewPlugin(timeout_s=30)
    (tool,) = plugin.contribute_tools()
    assert isinstance(tool, AdjustViewTool) and tool is plugin.contribute_tools()[0]
    assert tool.timeout_s == 30.0
    assert plugin.get_options() == {"timeout_s": 30.0}
    assert ViewPlugin().get_options() == {"timeout_s": 120.0}
    assert ViewPlugin(options={"timeout_s": 2}).tool.timeout_s == 5.0
    assert ViewPlugin(timeout_s=10_000).tool.timeout_s == 600.0
    assert plugin.presentation_contribution(PluginContext()) is None


@pytest.mark.parametrize("bad", ["soon", True, float("nan"), [1]])
def test_bad_timeout_fails_the_load(bad):
    with pytest.raises(PluginOptionError, match="timeout_s"):
        ViewPlugin(timeout_s=bad)
    with pytest.raises(PluginOptionError, match="timeout_s"):
        ViewPlugin(options={"timeout_s": bad})


def test_unknown_option_fails_the_load():
    with pytest.raises(PluginOptionError, match="nope"):
        ViewPlugin(options={"nope": 1})


def test_runtime_option_change_is_clamped_and_reaches_the_tool():
    plugin = ViewPlugin()
    assert plugin.set_options({"timeout_s": 1}) == {"timeout_s": 5.0}
    assert plugin.tool.timeout_s == 5.0
    plugin.set_options({"timeout_s": 300})
    assert plugin.tool.timeout_s == 300.0
    with pytest.raises(PluginOptionError):
        plugin.set_options({"timeout_s": "later"})
    assert plugin.tool.timeout_s == 300.0


class TestGate:
    async def test_off_by_default_contributes_nothing(self, tmp_path):
        agent = await kt.Agent.build(
            _cfg(tmp_path), llm=ScriptedLLM(["x"]), pwd=str(tmp_path)
        )
        assert not agent.plugins.is_enabled("ui.view")
        assert "adjust_view" not in agent.registry.list_tools()
        assert "adjust_view" not in agent.get_system_prompt()

    async def test_on_without_a_kt_view_client_costs_no_prompt_bytes(self, tmp_path):
        off = await kt.Agent.build(
            _cfg(tmp_path), llm=ScriptedLLM(["x"]), pwd=str(tmp_path)
        )
        baseline = off.get_system_prompt()
        agent = await kt.Agent.build(
            _cfg(tmp_path, plugins=[{"name": "ui.view", "enabled": True}]),
            llm=ScriptedLLM(["x"]),
            pwd=str(tmp_path),
        )
        assert agent.plugins.is_enabled("ui.view")
        assert "adjust_view" in agent.registry.list_tools()
        assert "adjust_view" not in _visible(agent)
        assert agent.get_system_prompt() == baseline
        other = _Client({"kt.app": 1, "kt.ui": 1})
        agent.output_router.add_secondary(other)
        assert "adjust_view" not in _visible(agent)
        assert "adjust_view" not in agent.get_system_prompt()

    async def test_on_with_a_kt_view_client_is_visible(self, tmp_path):
        agent = await kt.Agent.build(
            _cfg(tmp_path, plugins=[{"name": "ui.view", "enabled": True}]),
            llm=ScriptedLLM(["x"]),
            pwd=str(tmp_path),
        )
        client = _Client({"kt.view": 1})
        agent.output_router.add_secondary(client)
        assert "adjust_view" in _visible(agent)
        agent.refresh_system_prompt()
        prompt = agent.get_system_prompt()
        assert "`adjust_view`" in prompt
        assert "`applied` is the one outcome in which the view changed" in prompt
        names = [s.name for s in build_tool_schemas(agent.registry)]
        assert "adjust_view" in names
        agent.output_router.remove_secondary(client)
        assert "adjust_view" not in _visible(agent)
        agent.refresh_system_prompt()
        assert "adjust_view" not in agent.get_system_prompt()
        agent.plugins.disable("ui.view")
        assert "adjust_view" not in agent.registry.list_tools()
