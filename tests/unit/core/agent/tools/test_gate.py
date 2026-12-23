"""Unit tests for :mod:`kohakuterrarium.core.agent.tools.gate`.

A tool requiring a renderer stays out of the system prompt until an attached
output reports that renderer. A renderer change refreshes the prompt only
when the visible tool set changes, or a renderer a plugin's prompt section
depends on comes or goes, at once when idle and at the next LLM request
while a turn is running.
"""

import pytest

import kohakuterrarium as kt
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.agent.tools.gate import one_prompt_refresh
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.modules.plugin.base import BasePlugin, ToolVisibility
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.testing.llm import ScriptedLLM


class _ShowApp(BaseTool):
    requires_renderers = frozenset({"kt.app"})

    @property
    def tool_name(self) -> str:
        return "show_app"

    @property
    def description(self) -> str:
        return "Show an interactive app."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str | None:
        return "APP-GUIDANCE-MARKER"

    async def _execute(self, args, **kwargs):
        return ToolResult(output="shown")


def _cfg(tmp_path):
    return AgentConfig(
        name="gate_agent",
        system_prompt="You are a test agent.",
        include_hints_in_prompt=False,
        tool_format="bracket",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        # The gate is tested on its own: the default-on UI plugins also watch renderers.
        plugins=[
            {"name": "ui.apps", "enabled": False},
            {"name": "ui.declarative", "enabled": False},
        ],
    )


class _RendererFeed(NoneOutput):
    """A secondary output whose reported renderers the test sets."""

    def __init__(self, router):
        super().__init__()
        self.renderers: dict[str, int] = {}
        self._router = router
        router.add_secondary(self)

    def ui_renderers(self) -> dict[str, int]:
        return dict(self.renderers)

    def set(self, renderers):
        self.renderers = dict(renderers)
        self._router.refresh_renderers()


class _BoardPrompt(BasePlugin):
    """A plugin whose prompt section exists only while ``pkg.board`` is drawn."""

    name = "board_prompt"
    prompt_renderers = frozenset({"pkg.board"})

    def get_prompt_content(self, context):
        router = context.host_agent.output_router
        return "BOARD-SECTION" if "pkg.board" in router.ui_renderers() else None


class _Switched(BasePlugin):
    """A plugin that hides a tool and its prompt section until something is chosen."""

    name = "switched"
    chosen = False

    def get_tool_visibility(self, context):
        if self.chosen:
            return None
        return ToolVisibility(hidden_tools=frozenset({"show_app"}))

    def get_prompt_content(self, context):
        return "SWITCHED-SECTION" if self.chosen else None


async def _agent(tmp_path, responses=("ok",), plugins=()):
    agent = await kt.Agent.build(
        _cfg(tmp_path),
        llm=ScriptedLLM(list(responses)),
        tools=[_ShowApp()],
        plugins=list(plugins),
        pwd=str(tmp_path),
    )
    feed = _RendererFeed(agent.output_router)
    agent.watch_renderers()
    return agent, feed


def _count_refreshes(agent):
    calls = []
    original = agent._rebuild_system_prompt

    def counting():
        calls.append(1)
        original()

    agent._rebuild_system_prompt = counting
    return calls


class TestInitialPrompt:
    async def test_gated_tool_absent_from_the_initial_prompt(self, tmp_path):
        agent, _ = await _agent(tmp_path)
        prompt = agent.get_system_prompt()
        assert "show_app" not in prompt
        assert "APP-GUIDANCE-MARKER" not in prompt


class TestRendererChanges:
    async def test_attach_while_idle_refreshes_at_once(self, tmp_path):
        agent, feed = await _agent(tmp_path)
        feed.set({"kt.app": 1})
        prompt = agent.get_system_prompt()
        assert "`show_app`" in prompt and "APP-GUIDANCE-MARKER" in prompt

    async def test_detach_removes_the_tool_again(self, tmp_path):
        agent, feed = await _agent(tmp_path)
        feed.set({"kt.app": 1})
        feed.set({})
        assert "show_app" not in agent.get_system_prompt()

    async def test_unrelated_renderer_change_does_not_refresh(self, tmp_path):
        agent, feed = await _agent(tmp_path)
        calls = _count_refreshes(agent)
        feed.set({"kt.ui": 1})
        feed.set({"kt.ui": 1, "pkg.board": 2})
        assert calls == []

    async def test_same_tool_set_twice_refreshes_once(self, tmp_path):
        agent, feed = await _agent(tmp_path)
        calls = _count_refreshes(agent)
        feed.set({"kt.app": 1})
        feed.set({"kt.app": 2})
        assert calls == [1]

    async def test_change_during_a_turn_waits_for_the_next_request(self, tmp_path):
        agent, feed = await _agent(tmp_path)
        await agent._processing_lock.acquire()
        try:
            feed.set({"kt.app": 1})
            assert "show_app" not in agent.get_system_prompt()
            assert agent.apply_pending_prompt_refresh() is True
            assert "`show_app`" in agent.get_system_prompt()
            assert agent.apply_pending_prompt_refresh() is False
        finally:
            agent._processing_lock.release()

    async def test_change_reverted_during_a_turn_needs_no_refresh(self, tmp_path):
        agent, feed = await _agent(tmp_path)
        calls = _count_refreshes(agent)
        await agent._processing_lock.acquire()
        try:
            feed.set({"kt.app": 1})
            feed.set({})
            assert agent.apply_pending_prompt_refresh() is False
        finally:
            agent._processing_lock.release()
        assert calls == []

    async def test_controller_applies_the_deferred_refresh_before_its_call(
        self, tmp_path
    ):
        agent, feed = await _agent(tmp_path, responses=("hello",))
        await agent._processing_lock.acquire()
        feed.set({"kt.app": 1})
        agent._processing_lock.release()
        await agent.start()
        try:
            assert "show_app" not in agent.get_system_prompt()
            await agent.run("hi")
        finally:
            await agent.stop()
        assert "`show_app`" in agent.get_system_prompt()
        assert agent._prompt_refresh_pending is False

    async def test_plugin_prompt_renderer_refreshes_both_ways(self, tmp_path):
        agent, feed = await _agent(tmp_path, plugins=[_BoardPrompt()])
        assert "BOARD-SECTION" not in agent.get_system_prompt()
        calls = _count_refreshes(agent)
        feed.set({"kt.ui": 1})
        assert calls == [], "a renderer no plugin prompt depends on"
        feed.set({"kt.ui": 1, "pkg.board": 1})
        assert "BOARD-SECTION" in agent.get_system_prompt()
        feed.set({"kt.ui": 1, "pkg.board": 2})
        assert calls == [1], "a version change is not a presence change"
        feed.set({"kt.ui": 1})
        assert "BOARD-SECTION" not in agent.get_system_prompt()
        assert calls == [1, 1]

    async def test_disabled_plugin_renderer_is_not_watched(self, tmp_path):
        agent, feed = await _agent(tmp_path, plugins=[_BoardPrompt()])
        agent.plugins.disable("board_prompt")
        calls = _count_refreshes(agent)
        feed.set({"pkg.board": 1})
        assert calls == []
        assert agent.plugins.prompt_renderers() == frozenset()
        agent.plugins.enable("board_prompt")
        assert agent.plugins.prompt_renderers() == frozenset({"pkg.board"})

    async def test_router_without_change_events_is_left_alone(self, tmp_path):
        agent = await kt.Agent.build(
            _cfg(tmp_path),
            llm=ScriptedLLM(["ok"]),
            tools=[_ShowApp()],
            pwd=str(tmp_path),
        )
        agent.watch_renderers()
        assert "show_app" not in agent.get_system_prompt()
        assert agent.apply_pending_prompt_refresh() is False


@kt.tool
def first(x: str) -> str:
    """First tool."""
    return x


@kt.tool
def second(x: str) -> str:
    """Second tool."""
    return x


class TestOnePromptRefresh:
    async def test_changes_share_one_refresh_with_the_same_prompt(self, tmp_path):
        apart, _ = await _agent(tmp_path)
        together, _ = await _agent(tmp_path)
        calls = _count_refreshes(together)
        with one_prompt_refresh(together):
            together.add_tool(first)
            with one_prompt_refresh(together):
                together.set_system_prompt_section("team", "TEAM-SECTION")
            together.add_tool(second)
            assert calls == []
        apart.add_tool(first)
        apart.set_system_prompt_section("team", "TEAM-SECTION")
        apart.add_tool(second)
        assert calls == [1]
        assert "TEAM-SECTION" in together.get_system_prompt()
        assert together.get_system_prompt() == apart.get_system_prompt()

    async def test_no_change_no_refresh(self, tmp_path):
        agent, _ = await _agent(tmp_path)
        calls = _count_refreshes(agent)
        with one_prompt_refresh(agent):
            pass
        assert calls == []

    async def test_a_model_request_inside_sees_the_changes_so_far(self, tmp_path):
        agent, _ = await _agent(tmp_path, responses=("hello",))
        await agent.start()
        try:
            with one_prompt_refresh(agent):
                agent.add_tool(first)
                await agent.run("hi")
                calls = _count_refreshes(agent)
            assert "First tool." in agent.llm.call_log[-1][0]["content"]
            assert calls == []
        finally:
            await agent.stop()

    async def test_a_renderer_change_inside_drops_nothing(self, tmp_path):
        agent, feed = await _agent(tmp_path)
        with one_prompt_refresh(agent):
            agent.set_system_prompt_section("team", "TEAM-SECTION")
            feed.set({"kt.ui": 1})
        assert "TEAM-SECTION" in agent.get_system_prompt()

    async def test_a_failed_block_leaves_the_prompt_current(self, tmp_path):
        agent, _ = await _agent(tmp_path)
        with pytest.raises(RuntimeError, match="stop"):
            with one_prompt_refresh(agent):
                agent.add_tool(first)
                raise RuntimeError("stop")
        assert "First tool." in agent.get_system_prompt()
        agent.add_tool(second)
        assert "Second tool." in agent.get_system_prompt()

    def test_a_host_without_prompt_refresh_runs_the_block(self):
        ran = []
        with one_prompt_refresh(object()):
            ran.append(1)
        assert ran == [1]


class TestPluginVisibilityChanges:
    async def test_the_prompt_follows_at_the_next_request_both_ways(self, tmp_path):
        plugin = _Switched()
        agent, feed = await _agent(tmp_path, responses=["a"] * 4, plugins=[plugin])
        feed.set({"kt.app": 1})
        await agent.start()
        try:
            await agent.run("hi")
            calls = _count_refreshes(agent)
            await agent.run("hi")
            assert calls == [], "nothing changed"
            plugin.chosen = True
            await agent.run("hi")
            assert "SWITCHED-SECTION" in agent.llm.call_log[-1][0]["content"]
            plugin.chosen = False
            await agent.run("hi")
            assert "SWITCHED-SECTION" not in agent.llm.call_log[-1][0]["content"]
            assert calls == [1, 1]
        finally:
            await agent.stop()
