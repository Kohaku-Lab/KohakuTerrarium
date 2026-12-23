"""Unit tests for :mod:`kohakuterrarium.core.agent.mcp`."""

import types
from unittest.mock import AsyncMock

import pytest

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
        self.connect = AsyncMock(side_effect=self._connect_impl)
        self.disconnect = AsyncMock()
        self._connect_log: list[str] = []
        self._fail_on = fail_on or set()

    async def _connect_impl(self, config):
        self._connect_log.append(config.name)
        if config.name in self._fail_on:
            raise RuntimeError("connect failed")
        return types.SimpleNamespace(tools=[{"name": "t1"}, {"name": "t2"}])

    def list_servers(self):
        return list(self._servers)

    def may_connect(self, config):
        return True


@pytest.mark.parametrize("mode", ["compact", "full"])
async def test_refresh_preserves_replaced_prompt(tmp_path, mode):
    @kt.tool
    def probe() -> str:
        """Return a test response."""
        return "ok"

    llm = ScriptedLLM(["ok"])
    agent = await kt.Agent.build(
        AgentConfig(name="probe", mcp_tool_listing=mode),
        llm=llm,
        pwd=tmp_path,
        io="headless",
    )
    await agent.start()
    manager = agent._mcp_manager
    try:
        agent._mcp_manager = _FakeManager(
            server_list=[{"name": "sample-server", "status": "connected", "tools": []}]
        )
        inject_mcp_tools_into_prompt(agent)
        assert "sample-server" in agent.get_system_prompt()
        agent.update_system_prompt("CUSTOM", replace=True)
        agent.update_system_prompt("APPEND")
        agent.add_tool(probe)
        await agent.run("hello")
        assert llm.call_log[-1][0]["content"] == "CUSTOM\n\nAPPEND"
    finally:
        agent._mcp_manager = manager
        await agent.stop()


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

    def get_tool(self, name):
        return None


# ── init_mcp ─────────────────────────────────────────────────────


class TestInitMCP:
    async def test_no_configs_still_constructs_manager(self):
        # E7: the manager is ALWAYS built — the ``mcp_connect`` runtime
        # tool must work on a configless agent (it used to get None).
        a = _agent_with_mcp()
        await init_mcp(a)
        assert a._mcp_manager is not None
        assert a._mcp_manager.list_servers() == []

    async def test_connects_all_servers(self, monkeypatch):
        fake = _FakeManager()
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        a = _agent_with_mcp(
            mcp_configs=[
                {"name": "s1", "transport": "stdio", "command": "echo"},
                {"name": "s2", "transport": "stdio", "command": "ls"},
            ]
        )
        await init_mcp(a)
        assert a._mcp_manager is fake
        assert fake._connect_log == ["s1", "s2"]

    async def test_headers_reach_the_server_config(self, monkeypatch):
        fake = _FakeManager()
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        auth = {"Authorization": "Bearer t0ken"}
        a = _agent_with_mcp(
            mcp_configs=[
                {
                    "name": "remote",
                    "transport": "streamable_http",
                    "url": "http://h/mcp",
                    "headers": auth,
                },
                {"name": "plain", "transport": "stdio", "command": "echo"},
            ]
        )
        await init_mcp(a)
        configs = {c.args[0].name: c.args[0] for c in fake.connect.await_args_list}
        assert configs["remote"].headers == auth
        assert configs["plain"].headers == {}

    async def test_registry_style_entry_has_env_vars_expanded(self, monkeypatch):
        fake = _FakeManager()
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        monkeypatch.setenv("KT_UT_SANDBOX_TOKEN", "s3cret")
        a = _agent_with_mcp(
            mcp_configs=[
                {
                    "name": "sandbox",
                    "transport": "streamable_http",
                    "url": "http://h/mcp",
                    "headers": {"Authorization": "Bearer ${KT_UT_SANDBOX_TOKEN}"},
                }
            ]
        )
        await init_mcp(a)
        sent = fake.connect.await_args_list[0].args[0]
        assert sent.headers == {"Authorization": "Bearer s3cret"}
        assert a.config.mcp_servers[0]["headers"] == {
            "Authorization": "Bearer ${KT_UT_SANDBOX_TOKEN}"
        }

    async def test_unset_env_var_skips_the_server_with_a_clear_warning(
        self, monkeypatch, caplog
    ):
        fake = _FakeManager()
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        monkeypatch.delenv("KT_UT_MISSING_TOKEN", raising=False)
        a = _agent_with_mcp(
            mcp_configs=[
                {
                    "name": "sandbox",
                    "transport": "streamable_http",
                    "url": "http://h/mcp",
                    "headers": {"Authorization": "Bearer ${KT_UT_MISSING_TOKEN}"},
                },
                {"name": "plain", "transport": "stdio", "command": "echo"},
            ]
        )
        with caplog.at_level("WARNING"):
            await init_mcp(a)
        assert fake._connect_log == ["plain"]
        warnings = [r for r in caplog.records if r.levelname == "WARNING"]
        assert [getattr(r, "error", "") for r in warnings] == [
            "environment variable KT_UT_MISSING_TOKEN is not set "
            "(used in headers of server sandbox)"
        ]

    async def test_skips_non_dict_entries(self, monkeypatch):
        fake = _FakeManager()
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        a = _agent_with_mcp(
            mcp_configs=[
                "not a dict",
                {"name": "s1", "transport": "stdio", "command": "echo"},
            ]
        )
        await init_mcp(a)
        assert fake._connect_log == ["s1"]

    async def test_empty_name_skipped(self, monkeypatch):
        fake = _FakeManager()
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        a = _agent_with_mcp(mcp_configs=[{"transport": "stdio", "command": "echo"}])
        await init_mcp(a)
        # Not connected — no name.
        assert fake._connect_log == []

    async def test_failed_connect_disconnects(self, monkeypatch):
        fake = _FakeManager(fail_on={"bad"})
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        a = _agent_with_mcp(
            mcp_configs=[
                {"name": "bad", "transport": "stdio", "command": "x"},
                {"name": "good", "transport": "stdio", "command": "y"},
            ]
        )
        await init_mcp(a)
        # Bad attempted; disconnect called for cleanup; good still connected.
        fake.disconnect.assert_awaited_with("bad")
        assert "good" in fake._connect_log


# ── inject_mcp_tools_into_prompt ─────────────────────────────────


class TestInjectMcpToolsIntoPrompt:
    def test_no_manager_no_op(self):
        a = _agent_with_mcp()
        inject_mcp_tools_into_prompt(a)
        assert a.prompts == []

    def test_no_servers_no_op(self):
        a = _agent_with_mcp()
        a._mcp_manager = _FakeManager(server_list=[])
        inject_mcp_tools_into_prompt(a)
        assert a.prompts == []

    def test_disconnected_server_skipped(self):
        a = _agent_with_mcp()
        a._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": "s",
                    "status": "disconnected",
                    "tools": [{"name": "t"}],
                }
            ]
        )
        inject_mcp_tools_into_prompt(a)
        # All servers disconnected → nothing added beyond the header.
        assert a.prompts == []

    def test_connected_server_renders_tools(self):
        a = _agent_with_mcp(mode="full")
        a._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": "fs",
                    "status": "connected",
                    "tools": [
                        {
                            "name": "read_file",
                            "description": "Read a file",
                            "input_schema": {
                                "properties": {
                                    "path": {
                                        "type": "string",
                                        "description": "file path",
                                    },
                                    "binary": {"type": "boolean"},
                                },
                                "required": ["path"],
                            },
                        }
                    ],
                }
            ]
        )
        inject_mcp_tools_into_prompt(a)
        assert len(a.prompts) == 1
        prompt = a.prompts[0]
        assert "Available MCP Tools" in prompt
        assert "### Server: fs" in prompt
        assert "**read_file**" in prompt
        assert "Read a file" in prompt
        # Required arg labelled.
        assert "`path`: string (required)" in prompt
        # Non-required arg present.
        assert "`binary`: boolean" in prompt

    def test_tool_without_description_or_schema(self):
        a = _agent_with_mcp(mode="full")
        a._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": "minimal",
                    "status": "connected",
                    "tools": [{"name": "x"}],  # no desc, no schema
                }
            ]
        )
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        # Tool listed without description.
        assert "**x**" in prompt
        # No "—" separator because no description.
        assert "**x** —" not in prompt

    def test_server_instructions_follow_the_server_heading(self):
        a = _agent_with_mcp(mode="full")
        a._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": "sandbox",
                    "status": "connected",
                    "instructions": "  Refer to files as sandbox:<name>/<path>.\n",
                    "tools": [{"name": "run"}],
                },
                {
                    "name": "fs",
                    "status": "connected",
                    "instructions": "",
                    "tools": [{"name": "read"}],
                },
            ]
        )
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        assert (
            "### Server: sandbox\n"
            "Refer to files as sandbox:<name>/<path>.\n"
            "- **run**" in prompt
        )
        assert "### Server: fs\n- **read**" in prompt

    def test_no_instructions_add_nothing(self):
        with_key = _agent_with_mcp(mode="full")
        with_key._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": "fs",
                    "status": "connected",
                    "instructions": "   ",
                    "tools": [{"name": "read"}],
                }
            ]
        )
        without_key = _agent_with_mcp(mode="full")
        without_key._mcp_manager = _FakeManager(
            server_list=[
                {"name": "fs", "status": "connected", "tools": [{"name": "read"}]}
            ]
        )
        inject_mcp_tools_into_prompt(with_key)
        inject_mcp_tools_into_prompt(without_key)
        assert with_key.prompts == without_key.prompts
        assert "### Server: fs\n- **read**" in with_key.prompts[-1]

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
        prompt = one.prompts[-1]
        assert prompt == hundred.prompts[-1]
        assert "## Available MCP Tools" in prompt
        assert "- demo — Use demo tools." in prompt
        assert "second line" not in prompt
        assert "demo_0" not in prompt
        assert "x" * 50 not in prompt
        assert "mcp_list(" in prompt
        assert "mcp_call(" in prompt
        assert len(prompt) < 1000
        assert all(len(line) <= MAX_LINE_CHARS for line in prompt.splitlines())

    def test_compact_summarizes_first_nonempty_instructions_line(self):
        a = _agent_with_mcp()
        a._mcp_manager = _FakeManager(
            server_list=[
                {
                    "name": "big",
                    "status": "connected",
                    "instructions": "\n\n   First   line "
                    + "a" * 500
                    + "\nSecond line",
                    "tools": [],
                }
            ]
        )
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        assert "First line" in prompt
        assert "Second line" not in prompt
        assert "a" * 500 not in prompt
        assert len(prompt) < 1000
        assert all(len(line) <= MAX_LINE_CHARS for line in prompt.splitlines())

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
        assert all(len(line) <= MAX_LINE_CHARS for line in prompt.splitlines())

    def test_compact_overflow_omits_unavailable_mcp_list_guidance(self):
        a = _agent_with_mcp(registry=_Registry(["bash"]))
        a._mcp_manager = _FakeManager(
            server_list=[self._server([], name=f"s{i}") for i in range(25)]
        )
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        assert "- ... and 5 more connected servers" in prompt
        assert "mcp_list" not in prompt
        assert "mcp_call" not in prompt

    def test_compact_omits_guidance_for_unavailable_tools(self):
        a = _agent_with_mcp(registry=_Registry(["bash"]))
        a._mcp_manager = _FakeManager(server_list=[self._server([], instructions="")])
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        assert "## Available MCP Tools" in prompt
        assert "- demo" in prompt
        assert "mcp_list(" not in prompt
        assert "mcp_call(" not in prompt

    def test_compact_guides_only_visible_mcp_tools(self):
        a = _agent_with_mcp(
            registry=_Registry(["mcp_list", "mcp_call"], disabled=("mcp_call",))
        )
        a._mcp_manager = _FakeManager(server_list=[self._server([], instructions="")])
        inject_mcp_tools_into_prompt(a)
        prompt = a.prompts[-1]
        assert "mcp_list(" in prompt
        assert "mcp_call(" not in prompt

        b = _agent_with_mcp(registry=_Registry(["mcp_call"]))
        b._mcp_manager = _FakeManager(server_list=[self._server([], instructions="")])
        inject_mcp_tools_into_prompt(b)
        prompt = b.prompts[-1]
        assert "mcp_call(" in prompt
        assert "mcp_list(" not in prompt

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

    def test_listing_mode_is_independent_of_tool_doc_mode(self):
        tool = {
            "name": "read",
            "description": "Read a file",
            "input_schema": {
                "properties": {"path": {"type": "string", "description": "file path"}},
                "required": ["path"],
            },
        }
        compact = _agent_with_mcp(mode="compact", tool_doc_mode="full")
        compact._mcp_manager = _FakeManager(
            server_list=[self._server([tool], instructions="")]
        )
        inject_mcp_tools_into_prompt(compact)
        prompt = compact.prompts[-1]
        assert "**read**" not in prompt
        assert "`path`" not in prompt

        full = _agent_with_mcp(mode="full", tool_doc_mode="brief")
        full._mcp_manager = _FakeManager(
            server_list=[self._server([tool], instructions="")]
        )
        inject_mcp_tools_into_prompt(full)
        prompt = full.prompts[-1]
        assert "**read**" in prompt
        assert "`path`: string (required)" in prompt

    def test_missing_config_defaults_to_compact(self):
        prompts: list[str] = []
        a = types.SimpleNamespace(
            _mcp_manager=_FakeManager(
                server_list=[
                    {
                        "name": "fs",
                        "status": "connected",
                        "tools": [{"name": "read", "description": "Read a file"}],
                    }
                ]
            ),
            set_system_prompt_section=lambda owner, content: prompts.append(content),
        )
        inject_mcp_tools_into_prompt(a)
        assert "**read**" not in prompts[-1]
        assert "mcp_list(" in prompts[-1]


# ── disconnect failure path during connect cleanup (lines 60-61) ──


class TestFailedConnectDisconnectFailure:
    async def test_disconnect_failure_silently_swallowed(self, monkeypatch):
        from unittest.mock import AsyncMock

        fake = _FakeManager(fail_on={"bad"})
        # Make disconnect also raise.
        fake.disconnect = AsyncMock(side_effect=RuntimeError("disconnect failed"))
        monkeypatch.setattr(am, "MCPClientManager", lambda: fake)
        a = _agent_with_mcp(
            mcp_configs=[
                {"name": "bad", "transport": "stdio", "command": "x"},
            ]
        )
        # Should not raise — disconnect failure is swallowed.
        await init_mcp(a)
