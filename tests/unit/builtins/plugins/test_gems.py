"""The ``gems`` plugin: tools and words of a Gem, and nothing for anybody else."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugin_catalog import lookup_plugin
from kohakuterrarium.builtins.plugins.gems.plugin import (
    DESK_KEY,
    REPLACED_TOOLS,
    GemsPlugin,
)
from kohakuterrarium.builtins.plugins.gems.specs import (
    TOOL_NAMES,
    TOOL_SPECS,
    TOPICS,
)
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.studio.manage.caller import Outcome


class Desk:
    def __init__(self, agent):
        self.agent, self.calls = agent, []

    def belongs_to(self, agent):
        return agent is self.agent

    def prompt(self):
        return "## Your life"

    async def call(self, name, args):
        self.calls.append((name, args))
        return Outcome("no such session", failed=True) if args else Outcome("ok")


@pytest.fixture
async def plugged():
    """A plugin in a creature, and the desk that is put there when it is a Gem."""
    agent = SimpleNamespace(environment=Environment("e"))
    context = PluginContext(agent_name="Ruby", _host_agent=agent)
    plugin = GemsPlugin()
    await plugin.on_load(context)
    return plugin, context, agent


async def test_without_a_desk_it_offers_nothing(plugged):
    plugin, context, agent = plugged
    assert plugin.get_prompt_content(context) is None
    assert plugin.get_tool_visibility(context).hidden_tools == TOOL_NAMES
    assert plugin.doc_topics(context) == []
    assert plugin.doc_topic("life", context) is None
    result = await plugin.contribute_tools()[0].execute({})
    assert "not a Gem" in result.error
    agent.environment.register(DESK_KEY, Desk(object()))
    assert plugin.get_prompt_content(context) is None, "a child of a Gem is none"


async def test_its_info_shows_only_in_a_gem(plugged):
    plugin, context, agent = plugged
    (own,) = [t for t in plugin.contribute_tools() if t.tool_name == "info"]
    agent.registry = Registry()
    agent.registry.register_tool(own)
    assert "info" in plugin.get_tool_visibility(context).hidden_tools
    agent.environment.register(DESK_KEY, Desk(agent))
    assert "info" not in plugin.get_tool_visibility(context).hidden_tools


async def test_with_a_desk_it_is_a_gem(plugged):
    plugin, context, agent = plugged
    desk = Desk(agent)
    agent.environment.register(DESK_KEY, desk)
    assert plugin.get_prompt_content(context) == "## Your life"
    assert plugin.get_tool_visibility(context).hidden_tools == REPLACED_TOOLS
    assert plugin.doc_topics(context) == [*TOPICS, "ways"]
    assert plugin.doc_topic("change", context) == TOPICS["change"]
    look = plugin.contribute_tools()[0]
    good, bad = await look.execute({}), await look.execute({"at": "x"})
    assert (good.output, good.error) == ("ok", None)
    assert bad.error == "no such session"
    assert desk.calls == [("kt_look", {}), ("kt_look", {"at": "x"})]


def test_the_catalog_knows_it():
    assert lookup_plugin("gems")["class"] == GemsPlugin.__name__


def test_the_tools_stay_small():
    tools = GemsPlugin().contribute_tools()
    assert {t.tool_name for t in tools} == TOOL_NAMES | {"info"}
    assert len(json.dumps(list(TOOL_SPECS)).encode()) < 4700
    for tool in [t for t in tools if t.tool_name in TOOL_NAMES]:
        assert len(tool.description) <= 160, tool.tool_name
        assert tool.get_parameters_schema()["type"] == "object"
