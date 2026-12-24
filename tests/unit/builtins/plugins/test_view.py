"""Unit tests for the ``ui.view`` builtin plugin."""

import pytest

import kohakuterrarium as kt
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.tools.gate import visible_tool_names
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.builtins.plugins.view.plugin import ViewPlugin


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


def test_the_timeout_stays_within_its_bounds():
    plugin = ViewPlugin(timeout_s=30)
    (tool,) = plugin.contribute_tools()
    assert tool.timeout_s == 30.0
    assert ViewPlugin(options={"timeout_s": 2}).tool.timeout_s == 5.0
    assert ViewPlugin(timeout_s=10_000).tool.timeout_s == 600.0
    plugin.set_options({"timeout_s": 300})
    assert tool.timeout_s == 300.0
    for bad in ("soon", True, float("nan"), [1]):
        with pytest.raises(PluginOptionError, match="timeout_s"):
            ViewPlugin(timeout_s=bad)
        with pytest.raises(PluginOptionError, match="timeout_s"):
            plugin.set_options({"timeout_s": bad})
    with pytest.raises(PluginOptionError, match="nope"):
        ViewPlugin(options={"nope": 1})
    assert tool.timeout_s == 300.0


async def test_the_tool_is_there_while_a_client_can_change_its_view(tmp_path):
    async def build(**given):
        config = _cfg(tmp_path, **given)
        return await kt.Agent.build(config, llm=ScriptedLLM(["x"]), pwd=str(tmp_path))

    off = await build()
    assert "adjust_view" not in off.registry.list_tools()
    agent = await build(plugins=[{"name": "ui.view", "enabled": True}])

    def seen():
        agent.refresh_system_prompt()
        offered = "adjust_view" in _visible(agent)
        assert ("`adjust_view`" in agent.get_system_prompt()) is offered
        return offered

    assert not seen() and agent.get_system_prompt() == off.get_system_prompt()
    agent.output_router.add_secondary(_Client({"kt.app": 1, "kt.ui": 1}))
    assert not seen()
    client = _Client({"kt.view": 1})
    agent.output_router.add_secondary(client)
    assert seen()
    agent.output_router.remove_secondary(client)
    assert not seen()
    agent.plugins.disable("ui.view")
    assert "adjust_view" not in agent.registry.list_tools()
