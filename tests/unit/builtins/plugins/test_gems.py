"""The ``gems`` plugin: tools and words of a Gem, and nothing for anybody else."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.gems.plugin import (
    DESK_KEY,
    REPLACED_TOOLS,
    GemsPlugin,
)
from kohakuterrarium.builtins.plugins.gems.specs import (
    TOOL_NAMES,
    GEM_SPECS,
    TOOL_SPECS,
    TOPICS,
)
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import PluginContext


class Desk:
    def __init__(self, agent):
        self.agent = agent

    def belongs_to(self, agent):
        return agent is self.agent

    def prompt(self):
        return "## Your life"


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


async def test_with_a_desk_it_is_a_gem(plugged):
    plugin, context, agent = plugged
    (own,) = [t for t in plugin.contribute_tools() if t.tool_name == "info"]
    agent.registry = Registry()
    agent.registry.register_tool(own)
    assert "info" in plugin.get_tool_visibility(context).hidden_tools
    agent.environment.register(DESK_KEY, Desk(agent))
    assert plugin.get_tool_visibility(context).hidden_tools == REPLACED_TOOLS
    assert plugin.get_prompt_content(context) == "## Your life"
    assert plugin.doc_topics(context) == [*TOPICS, "ways"]
    assert plugin.doc_topic("change", context) == TOPICS["change"]


def test_the_tools_stay_small():
    tools = GemsPlugin().contribute_tools()
    assert {t.tool_name for t in tools} == TOOL_NAMES | {"info"}
    assert len(json.dumps(list(TOOL_SPECS)).encode()) < 4700
    assert len(json.dumps(list(GEM_SPECS)).encode()) < 5600
    for tool in [t for t in tools if t.tool_name in TOOL_NAMES]:
        assert len(tool.description) <= 160, tool.tool_name
        assert tool.get_parameters_schema()["type"] == "object"
