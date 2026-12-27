"""Unit tests for :mod:`kohakuterrarium.core.agent.mcp`."""

import types
from unittest.mock import AsyncMock


import kohakuterrarium as kt
from kohakuterrarium.core.agent import mcp as am
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.core.agent.mcp import (
    init_mcp,
    inject_mcp_tools_into_prompt,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.mcp.listing import MAX_LINE_CHARS


class _FakeManager:
    def __init__(self, *, server_list=None, fail_on=None):
        self._servers = server_list or []
        self.held: list[str] = []
        self.missing: dict[str, str] = {}
        self._fail_on = fail_on or set()
        self.folder = lambda: None
        self.on_change = lambda: None
        self.folder_changed = AsyncMock()

    async def connect(self, config):
        self.held.append(config.name)
        if config.name in self._fail_on:
            raise RuntimeError("connect failed")
        return types.SimpleNamespace(tools=[{"name": "t1"}, {"name": "t2"}])

    async def disconnect(self, name):
        if name in self.held:
            self.held.remove(name)

    def list_servers(self):
        return list(self._servers)

    def may_connect(self, config):
        return True


async def test_a_plugins_own_listing_stays_until_the_listing_is_written_again(tmp_path):
    @kt.tool
    def probe() -> str:
        """Return a test response."""
        return "ok"

    agent = await kt.Agent.build(
        AgentConfig(name="probe"), llm=ScriptedLLM(["ok"]), pwd=tmp_path, io="headless"
    )
    await agent.start()
    manager = agent._mcp_manager
    try:
        agent._mcp_manager = _FakeManager(
            server_list=[
                {"name": name, "status": "connected", "tools": []}
                for name in ("alpha", "beta")
            ]
        )
        agent._inject_mcp_tools_into_prompt()
        full_list = agent._managed_prompt_sections["mcp"]
        agent.set_system_prompt_section("mcp", "## My MCP servers\n- beta")
        agent.add_tool(probe)
        assert "- alpha" not in agent.get_system_prompt()
        assert "## My MCP servers\n- beta" in agent.get_system_prompt()

        agent.set_system_prompt_section("mcp", full_list)
        agent.registry.set_tool_enabled("mcp_call", False)
        agent.refresh_system_prompt()
        assert "- alpha" in agent.get_system_prompt()
        assert "Use mcp_call(" not in agent.get_system_prompt()

        agent.set_system_prompt_section("mcp", "## My MCP servers\n- beta")
        agent._inject_mcp_tools_into_prompt()
        assert "- alpha" in agent.get_system_prompt()
    finally:
        agent._mcp_manager = manager
        await agent.stop()


def _agent_with_mcp(
    *, mcp_configs=None, mode="compact", tool_doc_mode="standard", registry=None
):
    prompts: list[str] = []
    return types.SimpleNamespace(
        config=types.SimpleNamespace(
            mcp_servers=mcp_configs or [],
            mcp_tool_listing=mode,
            tool_doc_mode=tool_doc_mode,
        ),
        _mcp_manager=None,
        prompts=prompts,
        registry=registry,
        set_system_prompt_section=lambda owner, content: prompts.append(content),
    )


class _Registry:
    """Minimal registry surface read by visible_catalog."""

    def __init__(self, names, disabled=()):
        self._names = list(names)
        self.disabled_tools = frozenset(disabled)

    def list_tools(self):
        return list(self._names)

    def list_subagents(self):
        return []

    def get_tool(self, name):
        return None


# ── init_mcp ─────────────────────────────────────────────────────


async def test_a_server_that_cannot_be_used_leaves_the_others(monkeypatch):
    fake = _FakeManager(fail_on={"bad"})
    monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
    monkeypatch.delenv("KT_UT_MISSING_TOKEN", raising=False)
    unset = {"Authorization": "Bearer ${KT_UT_MISSING_TOKEN}"}
    a = _agent_with_mcp(
        mcp_configs=[
            {
                "name": "sandbox",
                "transport": "streamable_http",
                "url": "http://h/mcp",
                "headers": unset,
            },
            {"name": "bad", "transport": "stdio", "command": "x"},
            {"name": "good", "transport": "stdio", "command": "y"},
        ]
    )
    await init_mcp(a)
    # What a failed connection left behind is cleared away.
    assert fake.held == ["good"]


# ── inject_mcp_tools_into_prompt ─────────────────────────────────


class TestInjectMcpToolsIntoPrompt:

    def test_long_instructions_are_capped_with_a_marker(self):
        long_text = "a" * (am.MAX_SERVER_INSTRUCTIONS_CHARS + 500)
        a = _agent_with_mcp(mode="full")
        a._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": "big",
                    "status": "connected",
                    "instructions": long_text,
                    "tools": [],
                }
            ]
        )
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        assert (
            "a" * am.MAX_SERVER_INSTRUCTIONS_CHARS
            + "\n[... 500 more characters of server instructions truncated]"
            in prompt
        )
        assert "a" * (am.MAX_SERVER_INSTRUCTIONS_CHARS + 1) not in prompt


class TestCompactMcpToolListing:
    @staticmethod
    def _server(tools, *, name="demo", instructions="Use demo tools.\nsecond line"):
        return {
            "name": name,
            "transport": "stdio",
            "status": "connected",
            "instructions": instructions,
            "tools": tools,
        }

    def test_default_listing_is_compact_and_bounded_for_1_and_100_tools(self):
        one = _agent_with_mcp()
        one._mcp_manager = _FakeManager(
            server_list=[
                self._server(
                    [
                        {
                            "name": "demo_0",
                            "description": "x" * 2000,
                            "input_schema": {"properties": {"arg": {"type": "string"}}},
                        }
                    ]
                )
            ]
        )
        hundred = _agent_with_mcp()
        hundred._mcp_manager = _FakeManager(
            server_list=[
                self._server(
                    [
                        {"name": f"demo_{i}", "description": "x" * 2000}
                        for i in range(100)
                    ]
                )
            ]
        )
        inject_mcp_tools_into_prompt(one)
        inject_mcp_tools_into_prompt(hundred)
        assert "- demo — Use demo tools. (1 tool: demo_0)" in one.prompts[-1]
        prompt = hundred.prompts[-1]
        assert "## Available MCP Tools" in prompt
        assert "- demo — Use demo tools. (100 tools: demo_0, demo_1," in prompt
        assert "second line" not in prompt
        assert "demo_99" not in prompt
        assert "x" * 50 not in prompt
        assert "mcp_list(" in prompt
        assert "mcp_call(" in prompt
        assert len(prompt) < 1400

    def test_compact_bounds_server_count_and_names(self):
        a = _agent_with_mcp()
        a._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": f"server{i}-" + "n" * 300,
                    "status": "connected",
                    "instructions": "i" * 300,
                    "tools": [],
                }
                for i in range(30)
            ]
        )
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        assert "server0-" in prompt
        assert "server19-" in prompt
        assert "server20-" not in prompt
        assert "... and 10 more connected servers" in prompt
        assert "n" * 90 not in prompt
        assert "i" * 200 not in prompt
        assert len(prompt) < 5000

    def test_compact_mentions_resources_only_when_a_server_has_them(self):
        def prompt_for(has_resources, tools):
            a = _agent_with_mcp(registry=_Registry(tools))
            server = {**self._server([]), "has_resources": has_resources}
            a._mcp_manager = _FakeManager(server_list=[self._server([]), server])
            inject_mcp_tools_into_prompt(a)
            return a.prompts[-1]

        both = ["mcp_list_resources", "mcp_read_resource"]
        with_resources = prompt_for(True, both)
        assert "mcp_list_resources(server=" in with_resources
        assert "mcp_read_resource(server=" in with_resources
        assert all(len(line) < MAX_LINE_CHARS for line in with_resources.splitlines())
        assert "resource" not in prompt_for(False, both)
        assert "resource" not in prompt_for(True, ["mcp_list", "mcp_call"])
