"""Live provider-tool synchronization: tools come and go with the model's provider."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.agent.tools.provider_tools import sync_provider_tools
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.registry import Registry


def _model(provider, *offered):
    return SimpleNamespace(
        provider_name=provider, provider_native_tools=frozenset(offered)
    )


def _agent(llm, *configured):
    agent = SimpleNamespace(
        registry=Registry(),
        executor=Executor(),
        llm=llm,
        config=AgentConfig(name="a"),
        refresh_count=0,
    )
    for name in configured:
        tool = get_builtin_tool(name)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)

    def refresh():
        agent.refresh_count += 1

    agent.refresh_system_prompt = refresh
    return agent


def _tools(agent):
    names = set(agent.registry.list_tools())
    assert set(agent.executor.list_tools()) == names
    return names


def test_the_tools_a_provider_offers_come_and_go_with_it():
    grok = _model("grok-subscription", "grok_image_gen", "video_gen")
    agent = _agent(grok, "bash")
    sync_provider_tools(agent)
    assert _tools(agent) == {"bash", "image_gen", "video_gen"}
    assert agent.refresh_count == 1
    sync_provider_tools(agent)
    assert agent.refresh_count == 1, "nothing changed"
    agent.llm = _model("openai")
    sync_provider_tools(agent)
    assert _tools(agent) == {"bash"}
    assert agent.refresh_count == 2


@pytest.mark.usefixtures("native_image_gen")
@pytest.mark.parametrize(
    "configured, stays",
    [("video_gen", True), ("image_gen", False)],
    ids=["one that runs here", "one that only its provider runs"],
)
def test_a_configured_tool_leaves_only_when_the_provider_cannot_run_it(
    configured, stays
):
    agent = _agent(_model("openai"), configured)
    sync_provider_tools(agent)
    assert (configured in _tools(agent)) is stays
