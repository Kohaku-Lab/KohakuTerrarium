"""Unit tests for ``mcp/tools.py`` — the MCP meta-tools.

CLAUDE.md: MCP tools are NOT injected as native tools — the agent uses
``mcp_list`` / ``mcp_call`` / ``mcp_list_resources`` / ``mcp_read_resource``
/ ``mcp_connect`` / ``mcp_disconnect`` which route to the per-agent
``MCPClientManager``. These tests stub the manager (a deterministic fake)
and assert that each meta-tool routes correctly, formats its output as
documented, and surfaces precise errors.
"""

import types

import pytest
from mcp.types import ReadResourceResult
from pydantic import ValidationError

from kohakuterrarium.core.agent.mcp import inject_mcp_tools_into_prompt
from kohakuterrarium.errors import MCPConnectionError
from kohakuterrarium.llm.tools.schemas import _BUILTIN_SCHEMAS
from kohakuterrarium.mcp.listing import MAX_LINE_CHARS
from kohakuterrarium.mcp.tools import (
    MCPCallTool,
    MCPConnectTool,
    MCPDisconnectTool,
    MCPListResourcesTool,
    MCPListTool,
    MCPReadResourceTool,
    _get_mcp_manager,
)

# ---------------------------------------------------------------------------
# Fake manager + context
# ---------------------------------------------------------------------------


class _FakeManager:
    """Deterministic stand-in for MCPClientManager.

    Records every routed call so tests can assert the meta-tool delegated
    with the exact arguments.
    """

    def __init__(self, *, servers=None, server_tools=None, connect_result=None):
        self._servers = servers if servers is not None else []
        self._server_tools = server_tools or {}
        self._connect_result = connect_result
        self.connect_calls = []
        self.call_tool_calls = []
        self.read_resource_calls = []
        self.disconnect_calls = []
        self.disconnect_return = True

    def list_servers(self):
        return self._servers

    def get_server_tools(self, name):
        if name not in self._server_tools:
            raise ValueError(f"MCP server not found: {name}")
        return self._server_tools[name]

    async def connect(self, config):
        self.connect_calls.append(config)
        if isinstance(self._connect_result, Exception):
            raise self._connect_result
        return self._connect_result

    async def call_tool(self, server, tool, args):
        self.call_tool_calls.append((server, tool, args))
        if isinstance(self._call_result, Exception):
            raise self._call_result
        return self._call_result

    _call_result = "tool-output"

    async def list_resources(self, server):
        if isinstance(self._resources, Exception):
            raise self._resources
        return self._resources

    async def read_resource(self, server, uri):
        self.read_resource_calls.append((server, uri))
        if isinstance(self._content, Exception):
            raise self._content
        return self._content

    _resources = ()
    _content = "resource-text"

    async def disconnect(self, name):
        self.disconnect_calls.append(name)
        return self.disconnect_return


class _FakeAgent:
    def __init__(self, manager):
        self._mcp_manager = manager


class _FakeContext:
    def __init__(self, agent):
        self.agent = agent


def _ctx(manager):
    return _FakeContext(_FakeAgent(manager))


class _ConnInfo:
    def __init__(self, tools):
        self.tools = tools


# ---------------------------------------------------------------------------
# _get_mcp_manager
# ---------------------------------------------------------------------------


class TestGetMcpManager:
    def test_returns_manager_from_context(self):
        mgr = _FakeManager()
        assert _get_mcp_manager(_ctx(mgr)) is mgr

    def test_none_context_raises_runtimeerror(self):
        with pytest.raises(RuntimeError, match="MCP is not available"):
            _get_mcp_manager(None)

    def test_context_without_agent_raises(self):
        class _NoAgent:
            agent = None

        with pytest.raises(RuntimeError, match="No MCP manager found"):
            _get_mcp_manager(_NoAgent())

    def test_agent_without_manager_raises(self):
        class _Agent:
            _mcp_manager = None

        with pytest.raises(RuntimeError, match="Configure mcp_servers"):
            _get_mcp_manager(_FakeContext(_Agent()))


# ---------------------------------------------------------------------------
# mcp_list
# ---------------------------------------------------------------------------


def _server(name, tools=None, **extra):
    entry = {
        "name": name,
        "transport": extra.pop("transport", "stdio"),
        "status": extra.pop("status", "connected"),
        "error": extra.pop("error", ""),
        "instructions": extra.pop("instructions", ""),
        "tools": tools or [],
    }
    entry.update(extra)
    return entry


def _manager_with_servers(servers, **extra):
    return _FakeManager(
        servers=servers,
        server_tools={s["name"]: s.get("tools", []) for s in servers},
        **extra,
    )


class TestMcpListTool:
    async def test_no_manager_returns_error_result(self):
        result = await MCPListTool().execute({}, context=None)
        assert result.error is not None
        assert "MCP is not available" in result.error

    async def test_empty_server_list_prompts_connect(self):
        mgr = _FakeManager(servers=[])
        result = await MCPListTool().execute({}, context=_ctx(mgr))
        assert result.error is None
        assert result.exit_code == 0
        assert result.output == "No MCP servers connected. Use mcp_connect to add one."

    async def test_overview_is_bounded_server_summary(self):
        mgr = _FakeManager(
            servers=[
                _server(
                    "fs",
                    [
                        {"name": "read", "description": "Read a file"},
                        {"name": "write", "description": ""},
                    ],
                    instructions="Filesystem server\nsecond line",
                )
            ]
        )
        result = await MCPListTool().execute({}, context=_ctx(mgr))
        assert result.exit_code == 0
        assert result.output == (
            "Connected MCP servers:\n"
            "\n"
            "  fs (stdio, connected, 2 tools)\n"
            "    Filesystem server\n"
            "\n"
            "Total: 1 servers, showing 1-1.\n"
            "Use mcp_list(server=<name>) for tools, mcp_list(query=<words>) to search, "
            "or mcp_list(server=<name>, tool=<tool>) to inspect one."
        )
        assert "  - read" not in result.output
        assert "second line" not in result.output

    async def test_overview_shows_server_error_line(self):
        mgr = _FakeManager(
            servers=[
                _server(
                    "bad",
                    [],
                    transport="sse",
                    status="error",
                    error="connection refused",
                )
            ]
        )
        result = await MCPListTool().execute({}, context=_ctx(mgr))
        assert "  bad (sse, error, 0 tools)" in result.output
        assert "    Error: connection refused" in result.output

    async def test_overview_is_bounded_for_1_and_100_tools(self):
        one = _manager_with_servers(
            [_server("demo", [{"name": "demo_0", "description": "x" * 2000}])]
        )
        hundred = _manager_with_servers(
            [
                _server(
                    "demo",
                    [
                        {"name": f"demo_{i}", "description": "x" * 2000}
                        for i in range(100)
                    ],
                )
            ]
        )
        one_out = (await MCPListTool().execute({}, context=_ctx(one))).output
        hundred_out = (await MCPListTool().execute({}, context=_ctx(hundred))).output
        assert len(one_out) < 600
        assert len(hundred_out) < 600
        assert "demo_0" not in one_out
        assert "demo_0" not in hundred_out
        assert "x" * 50 not in hundred_out
        assert "100 tools" in hundred_out

    async def test_overview_paginates_servers(self):
        servers = [_server(f"server{i:02d}") for i in range(25)]
        mgr = _manager_with_servers(servers)
        first = await MCPListTool().execute({}, context=_ctx(mgr))
        assert "server00 (stdio, connected, 0 tools)" in first.output
        assert "server09 (stdio, connected, 0 tools)" in first.output
        assert "server10 (stdio, connected, 0 tools)" not in first.output
        assert "Total: 25 servers, showing 1-10." in first.output
        assert "Next page: offset=10 limit=10" in first.output

        second = await MCPListTool().execute(
            {"offset": 20, "limit": 10}, context=_ctx(mgr)
        )
        assert "server20" in second.output
        assert "server24" in second.output
        assert "Total: 25 servers, showing 21-25." in second.output
        assert "Next page:" not in second.output

    async def test_server_listing_shows_tool_summaries_not_parameters(self):
        tool = {
            "name": "read",
            "description": "Read a file",
            "input_schema": {
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        }
        mgr = _manager_with_servers([_server("fs", [tool])])
        result = await MCPListTool().execute({"server": "fs"}, context=_ctx(mgr))
        assert result.error is None
        assert result.output == (
            "MCP server: fs (stdio, connected, 1 tools)\n"
            "Total: 1 tools, showing 1-1.\n"
            "\n"
            "  - read — Read a file"
        )
        assert "Parameters:" not in result.output
        assert "path" not in result.output

    async def test_server_listing_paginates_and_caps_limit(self):
        tools = [{"name": f"tool_{i:03d}", "description": "desc"} for i in range(100)]
        mgr = _manager_with_servers([_server("big", tools)])
        first = await MCPListTool().execute({"server": "big"}, context=_ctx(mgr))
        assert "Total: 100 tools, showing 1-10." in first.output
        assert "  - tool_000 — desc" in first.output
        assert "  - tool_009 — desc" in first.output
        assert "tool_010" not in first.output
        assert "Next page: offset=10 limit=10" in first.output

        capped = await MCPListTool().execute(
            {"server": "big", "limit": 999}, context=_ctx(mgr)
        )
        assert "Total: 100 tools, showing 1-50." in capped.output
        assert "Next page: offset=50 limit=50" in capped.output
        assert "tool_050" not in capped.output

        tail = await MCPListTool().execute(
            {"server": "big", "offset": 90, "limit": 10}, context=_ctx(mgr)
        )
        assert "Total: 100 tools, showing 91-100." in tail.output
        assert "  - tool_099 — desc" in tail.output
        assert "tool_000" not in tail.output
        assert "Next page:" not in tail.output

    async def test_server_listing_unavailable_server_hides_tools(self):
        mgr = _FakeManager(
            servers=[
                _server(
                    "bad",
                    [],
                    transport="sse",
                    status="error",
                    error="boom",
                )
            ],
            server_tools={"bad": [{"name": "secret", "description": "hidden"}]},
        )
        result = await MCPListTool().execute({"server": "bad"}, context=_ctx(mgr))
        assert "MCP server: bad (sse, error, 1 tools)" in result.output
        assert "Error: boom" in result.output
        assert "No tools available: server is not connected." in result.output
        assert "secret" not in result.output

    async def test_tool_detail_renders_parameters_and_server_instructions(self):
        tool = {
            "name": "read",
            "description": "Read a file",
            "input_schema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path"},
                    "limit": {"type": "integer"},
                },
                "required": ["path"],
            },
        }
        mgr = _manager_with_servers(
            [
                _server(
                    "fs",
                    [tool],
                    instructions="  Refer to files as fs:<path>.\nMore detail.\n",
                )
            ]
        )
        result = await MCPListTool().execute(
            {"server": "fs", "tool": "read"}, context=_ctx(mgr)
        )
        assert result.error is None
        assert result.output == (
            "MCP server: fs (stdio, connected)\n"
            "Tool: read — Read a file\n"
            "Parameters:\n"
            "  - path: string (required)\n"
            "      File path\n"
            "  - limit: integer\n"
            "Server instructions:\n"
            "Refer to files as fs:<path>.\n"
            "More detail."
        )

    async def test_tool_detail_without_schema_or_instructions(self):
        mgr = _manager_with_servers([_server("fs", [{"name": "ping"}])])
        result = await MCPListTool().execute(
            {"server": "fs", "tool": "ping"}, context=_ctx(mgr)
        )
        assert "Tool: ping\n" in result.output
        assert "Parameters:\n  (none)\nServer instructions:\n(none)" in result.output

    async def test_tool_detail_requires_server(self):
        mgr = _manager_with_servers([_server("fs", [{"name": "read"}])])
        result = await MCPListTool().execute({"tool": "read"}, context=_ctx(mgr))
        assert result.error == (
            "Missing 'server' argument. Specify the server for this tool."
        )

    async def test_tool_detail_unknown_tool_and_server(self):
        mgr = _FakeManager(
            servers=[_server("fs", [{"name": "read"}])],
            server_tools={"fs": [{"name": "read"}]},
        )
        missing_tool = await MCPListTool().execute(
            {"server": "fs", "tool": "ghost"}, context=_ctx(mgr)
        )
        assert missing_tool.error == "Tool 'ghost' not found on server 'fs'"
        missing_server = await MCPListTool().execute(
            {"server": "ghost"}, context=_ctx(mgr)
        )
        assert missing_server.error == "MCP server not found: ghost"

    async def test_tool_detail_unavailable_server_returns_error(self):
        mgr = _FakeManager(
            servers=[_server("bad", [], status="error", error="boom")],
            server_tools={"bad": [{"name": "read"}]},
        )
        result = await MCPListTool().execute(
            {"server": "bad", "tool": "read"}, context=_ctx(mgr)
        )
        assert result.error == "MCP server 'bad' is not connected (error): boom"

    async def test_server_listing_is_bounded_but_detail_keeps_full_text(self):
        long_desc = "first line\nsecond line " + "x" * 1000
        long_param = "y" * 1000
        tool = {
            "name": "t",
            "description": long_desc,
            "input_schema": {
                "properties": {
                    "arg": {
                        "type": "string",
                        "description": long_param,
                    }
                }
            },
        }
        mgr = _manager_with_servers([_server("fs", [tool], instructions="z" * 5000)])
        detail = await MCPListTool().execute(
            {"server": "fs", "tool": "t"}, context=_ctx(mgr)
        )
        listing = await MCPListTool().execute({"server": "fs"}, context=_ctx(mgr))
        assert all(len(line) <= MAX_LINE_CHARS for line in listing.output.splitlines())
        assert "x" * 300 not in listing.output
        assert "first line second line" in listing.output
        # Detail is not a summary: descriptions keep their full text
        # (including newlines) and instructions keep the 4000-char cap.
        assert detail.error is None
        assert long_desc in detail.output
        assert long_param in detail.output
        assert "z" * 4000 in detail.output
        assert "z" * 4001 not in detail.output
        assert "more characters of server instructions truncated" in detail.output

    async def test_tool_detail_lists_all_parameters_without_pagination(self):
        props = {
            f"p{i:02d}": {
                "type": "string",
                "description": f"Param {i} " + "w" * 60,
            }
            for i in range(60)
        }
        tool = {
            "name": "many",
            "description": "Many params",
            "input_schema": {
                "properties": props,
                "required": ["p00"],
            },
        }
        mgr = _manager_with_servers([_server("fs", [tool])])
        result = await MCPListTool().execute(
            {"server": "fs", "tool": "many", "limit": 5, "offset": 50},
            context=_ctx(mgr),
        )
        assert result.error is None
        assert "Parameters:" in result.output
        assert "  - p00: string (required)" in result.output
        for i in range(60):
            assert f"  - p{i:02d}: string" in result.output
            assert f"Param {i} " + "w" * 60 in result.output
        assert "Next page:" not in result.output
        assert "  (none)" not in result.output

    async def test_pagination_hint_does_not_use_truncated_query(self):
        long_query = "q" * 120
        tools = [
            {"name": f"t{i}", "description": f"{long_query} match"} for i in range(2)
        ]
        mgr = _manager_with_servers([_server("fs", tools)])
        result = await MCPListTool().execute(
            {"query": long_query, "limit": 1}, context=_ctx(mgr)
        )
        assert "Total: 2 tools, showing 1-1." in result.output
        next_line = next(
            ln for ln in result.output.splitlines() if ln.startswith("Next page:")
        )
        assert next_line == "Next page: offset=1 limit=1"
        assert long_query not in next_line
        assert "..." not in next_line
        second = await MCPListTool().execute(
            {"query": long_query, "offset": 1, "limit": 1},
            context=_ctx(mgr),
        )
        assert "  - fs / t1 —" in second.output
        assert "Total: 2 tools, showing 2-2." in second.output

    async def test_query_searches_across_servers_by_server_tool_and_description(self):
        servers = [
            _server(
                "files",
                [{"name": "read", "description": "Open a file"}],
                instructions="Files instructions",
            ),
            _server(
                "math",
                [{"name": "add", "description": "Sum two values"}],
            ),
        ]
        mgr = _manager_with_servers(servers)
        by_server = await MCPListTool().execute({"query": "files"}, context=_ctx(mgr))
        assert "files / read" in by_server.output
        assert "math / add" not in by_server.output
        assert "Files instructions" not in by_server.output
        by_tool = await MCPListTool().execute({"query": "ADD"}, context=_ctx(mgr))
        assert "math / add" in by_tool.output
        assert "files / read" not in by_tool.output
        by_desc = await MCPListTool().execute(
            {"query": "sum values"}, context=_ctx(mgr)
        )
        assert "math / add" in by_desc.output

    async def test_query_uses_unicode_casefold_and_multiword_and(self):
        servers = [
            _server(
                "unicode",
                [
                    {
                        "name": "scan",
                        "description": "Café STRASSE read error",
                    }
                ],
            )
        ]
        mgr = _manager_with_servers(servers)
        upper = await MCPListTool().execute({"query": "CAFÉ straße"}, context=_ctx(mgr))
        assert "unicode / scan" in upper.output
        partial = await MCPListTool().execute(
            {"query": "café missing"}, context=_ctx(mgr)
        )
        assert partial.output == "No MCP tools matched 'café missing'."

    async def test_query_ranks_exact_name_first_and_keeps_stable_order(self):
        tools = [
            {"name": "read_file", "description": ""},
            {"name": "reader", "description": ""},
            {"name": "read", "description": ""},
        ]
        mgr = _manager_with_servers([_server("fs", tools)])
        result = await MCPListTool().execute({"query": "read"}, context=_ctx(mgr))
        lines = [line for line in result.output.splitlines() if line.startswith("  - ")]
        assert lines == [
            "  - fs / read",
            "  - fs / read_file",
            "  - fs / reader",
        ]

    async def test_query_scopes_to_server_and_validates_server(self):
        servers = [
            _server("fs", [{"name": "read", "description": "Read a file"}]),
            _server("math", [{"name": "read", "description": "Read a number"}]),
        ]
        mgr = _manager_with_servers(servers)
        scoped = await MCPListTool().execute(
            {"server": "math", "query": "read"}, context=_ctx(mgr)
        )
        assert "math / read" in scoped.output
        assert "fs / read" not in scoped.output
        no_match = await MCPListTool().execute(
            {"server": "math", "query": "file"}, context=_ctx(mgr)
        )
        assert no_match.output == "No MCP tools matched 'file' on server 'math'."
        unknown = await MCPListTool().execute(
            {"server": "ghost", "query": "read"}, context=_ctx(mgr)
        )
        assert unknown.error == "MCP server not found: ghost"

    async def test_query_paginates_with_total_and_next_page(self):
        tools = [{"name": f"tool_{i:03d}", "description": "common"} for i in range(60)]
        mgr = _manager_with_servers([_server("big", tools)])
        first = await MCPListTool().execute({"query": "common"}, context=_ctx(mgr))
        assert "Total: 60 tools, showing 1-10." in first.output
        assert "  - big / tool_000 — common" in first.output
        assert "tool_010" not in first.output
        assert "Next page: offset=10 limit=10" in first.output

        capped = await MCPListTool().execute(
            {"query": "common", "limit": 999}, context=_ctx(mgr)
        )
        assert "Total: 60 tools, showing 1-50." in capped.output
        assert "Next page: offset=50 limit=50" in capped.output
        assert "tool_050" not in capped.output

        tail = await MCPListTool().execute(
            {"query": "common", "offset": 50, "limit": 10},
            context=_ctx(mgr),
        )
        assert "Total: 60 tools, showing 51-60." in tail.output
        assert "  - big / tool_059 — common" in tail.output
        assert "Next page:" not in tail.output

        past = await MCPListTool().execute(
            {"query": "common", "offset": 100, "limit": 10},
            context=_ctx(mgr),
        )
        assert "Total: 60 tools, showing 0." in past.output
        assert "offset 100 is past the end" in past.output

    async def test_query_line_length_bounded(self):
        long_desc = "word " * 1000
        mgr = _manager_with_servers(
            [_server("fs", [{"name": "read", "description": long_desc}])]
        )
        result = await MCPListTool().execute({"query": "read"}, context=_ctx(mgr))
        assert all(len(line) <= MAX_LINE_CHARS for line in result.output.splitlines())
        assert "..." in result.output
        assert "word " * 100 not in result.output

    async def test_query_excludes_unavailable_server_tools(self):
        servers = [
            _server(
                "bad",
                [{"name": "secret", "description": "hidden"}],
                status="error",
                error="boom",
            ),
            _server("good", [{"name": "open", "description": "secret opener"}]),
        ]
        mgr = _manager_with_servers(servers)
        result = await MCPListTool().execute({"query": "secret"}, context=_ctx(mgr))
        assert "good / open" in result.output
        assert "bad / secret" not in result.output
        assert "Total: 1 tools" in result.output

    async def test_query_reads_live_manager_metadata(self):
        mgr = _manager_with_servers(
            [_server("alpha", [{"name": "one", "description": "first"}])]
        )
        first = await MCPListTool().execute({"query": "alpha"}, context=_ctx(mgr))
        assert "alpha / one" in first.output
        mgr._servers.append(_server("beta", [{"name": "two", "description": "second"}]))
        second = await MCPListTool().execute({"query": "beta"}, context=_ctx(mgr))
        assert "beta / two" in second.output
        mgr._servers = []
        empty = await MCPListTool().execute({}, context=_ctx(mgr))
        assert empty.output == "No MCP servers connected. Use mcp_connect to add one."
        mgr._servers = [_server("beta", [{"name": "two", "description": "second"}])]
        after = await MCPListTool().execute({"query": "alpha"}, context=_ctx(mgr))
        assert after.output == "No MCP tools matched 'alpha'."

    def test_metadata_is_stable(self):
        tool = MCPListTool()
        assert tool.tool_name == "mcp_list"
        assert tool.needs_context is True


# ---------------------------------------------------------------------------
# mcp_call
# ---------------------------------------------------------------------------


class TestMcpCallTool:
    async def test_routes_to_manager_with_exact_args(self):
        mgr = _FakeManager()
        mgr._call_result = "the result"
        result = await MCPCallTool().execute(
            {"server": "fs", "tool": "read", "args": {"path": "/x"}},
            context=_ctx(mgr),
        )
        assert result.output == "the result"
        assert result.exit_code == 0
        assert mgr.call_tool_calls == [("fs", "read", {"path": "/x"})]

    async def test_missing_server_arg_rejected(self):
        mgr = _FakeManager()
        result = await MCPCallTool().execute({"tool": "read"}, context=_ctx(mgr))
        assert result.error == (
            "Missing 'server' argument. Specify which MCP server to call."
        )
        assert mgr.call_tool_calls == []

    async def test_missing_tool_arg_rejected(self):
        mgr = _FakeManager()
        result = await MCPCallTool().execute({"server": "fs"}, context=_ctx(mgr))
        assert result.error == "Missing 'tool' argument. Specify which tool to call."

    async def test_json_string_args_parsed(self):
        mgr = _FakeManager()
        await MCPCallTool().execute(
            {"server": "fs", "tool": "read", "args": '{"path": "/y"}'},
            context=_ctx(mgr),
        )
        assert mgr.call_tool_calls == [("fs", "read", {"path": "/y"})]

    async def test_invalid_json_string_args_rejected(self):
        mgr = _FakeManager()
        result = await MCPCallTool().execute(
            {"server": "fs", "tool": "read", "args": "{not json}"},
            context=_ctx(mgr),
        )
        assert result.error == "Invalid JSON in 'args': {not json}"
        assert mgr.call_tool_calls == []

    async def test_missing_args_defaults_to_empty_dict(self):
        mgr = _FakeManager()
        await MCPCallTool().execute({"server": "fs", "tool": "read"}, context=_ctx(mgr))
        assert mgr.call_tool_calls == [("fs", "read", {})]

    async def test_manager_valueerror_surfaced_as_error(self):
        mgr = _FakeManager()
        mgr._call_result = ValueError("tool not found")
        result = await MCPCallTool().execute(
            {"server": "fs", "tool": "ghost"}, context=_ctx(mgr)
        )
        assert result.error == "tool not found"

    async def test_manager_generic_exception_wrapped(self):
        mgr = _FakeManager()
        mgr._call_result = RuntimeError("boom")
        result = await MCPCallTool().execute(
            {"server": "fs", "tool": "t"}, context=_ctx(mgr)
        )
        assert result.error == "MCP call failed: boom"

    async def test_no_manager_returns_error(self):
        result = await MCPCallTool().execute(
            {"server": "fs", "tool": "t"}, context=None
        )
        assert "MCP is not available" in result.error


# ---------------------------------------------------------------------------
# mcp_connect
# ---------------------------------------------------------------------------


def _resource(uri, *, name="", description="", template=False):
    return {
        "uri": uri,
        "name": name,
        "description": description,
        "mime_type": "",
        "template": template,
    }


class TestMcpListResourcesTool:
    async def test_lists_uris_with_descriptions_and_marks_templates(self):
        mgr = _FakeManager()
        mgr._resources = [
            _resource(
                "unity://selection", name="sel", description="Selected\n objects"
            ),
            _resource("unity://state", name="state"),
            _resource("unity://object/{id}", template=True),
        ]
        result = await MCPListResourcesTool().execute(
            {"server": "unity"}, context=_ctx(mgr)
        )
        assert result.exit_code == 0
        assert result.output.splitlines() == [
            "Resources on MCP server: unity",
            "Total: 3 resources, showing 1-3.",
            "",
            "  - unity://selection — Selected objects",
            "  - unity://state — state",
            "  - unity://object/{id} (template)",
        ]

    async def test_template_uri_cannot_add_lines(self):
        mgr = _FakeManager()
        mgr._resources = [_resource("unity://{a}\n  - unity://fake", template=True)]
        result = await MCPListResourcesTool().execute(
            {"server": "unity"}, context=_ctx(mgr)
        )
        assert result.output.splitlines()[3:] == [
            "  - unity://{a} - unity://fake (template)"
        ]

    async def test_long_uri_is_kept_whole_while_description_is_capped(self):
        uri = "unity://" + "p" * 400
        mgr = _FakeManager()
        mgr._resources = [_resource(uri, description="d" * 1000)]
        result = await MCPListResourcesTool().execute(
            {"server": "unity"}, context=_ctx(mgr)
        )
        line = result.output.splitlines()[-1]
        assert uri in line
        assert len(line) <= len(uri) + MAX_LINE_CHARS + 10

    async def test_pages_with_total_and_next_offset(self):
        mgr = _FakeManager()
        mgr._resources = [_resource(f"unity://r{i}") for i in range(5)]
        result = await MCPListResourcesTool().execute(
            {"server": "unity", "offset": 2, "limit": 2}, context=_ctx(mgr)
        )
        assert "Total: 5 resources, showing 3-4." in result.output
        assert "unity://r1" not in result.output
        assert "unity://r2" in result.output and "unity://r3" in result.output
        assert result.output.endswith("Next page: offset=4 limit=2")

    async def test_no_resources_reports_zero(self):
        result = await MCPListResourcesTool().execute(
            {"server": "unity"}, context=_ctx(_FakeManager())
        )
        assert result.output == (
            "Resources on MCP server: unity\nTotal: 0 resources, showing 0."
        )

    async def test_errors(self):
        tool = MCPListResourcesTool()
        mgr = _FakeManager()
        missing = await tool.execute({}, context=_ctx(mgr))
        assert "Missing 'server'" in missing.error
        mgr._resources = ValueError("MCP server 'fs' does not provide resources")
        refused = await tool.execute({"server": "fs"}, context=_ctx(mgr))
        assert refused.error == "MCP server 'fs' does not provide resources"
        mgr._resources = RuntimeError("boom")
        failed = await tool.execute({"server": "fs"}, context=_ctx(mgr))
        assert failed.error == "MCP resource list failed: boom"
        bare = await tool.execute({"server": "fs"}, context=None)
        assert "MCP is not available" in bare.error


class TestMcpReadResourceTool:
    async def test_malformed_server_reply_is_labelled_a_failure(self):
        with pytest.raises(ValidationError) as invalid:
            ReadResourceResult.model_validate({"contents": "nope"})
        mgr = _FakeManager()
        mgr._resources = mgr._content = invalid.value
        listed = await MCPListResourcesTool().execute(
            {"server": "unity"}, context=_ctx(mgr)
        )
        assert listed.error.startswith("MCP resource list failed: ")
        read = await MCPReadResourceTool().execute(
            {"server": "unity", "uri": "unity://a"}, context=_ctx(mgr)
        )
        assert read.error.startswith("MCP resource read failed: ")

    async def test_routes_to_manager_and_returns_the_text(self):
        mgr = _FakeManager()
        result = await MCPReadResourceTool().execute(
            {"server": "unity", "uri": "unity://selection"}, context=_ctx(mgr)
        )
        assert result.output == "resource-text"
        assert result.exit_code == 0
        assert mgr.read_resource_calls == [("unity", "unity://selection")]

    async def test_errors(self):
        tool = MCPReadResourceTool()
        mgr = _FakeManager()
        no_server = await tool.execute({"uri": "unity://a"}, context=_ctx(mgr))
        assert "Missing 'server'" in no_server.error
        no_uri = await tool.execute({"server": "unity"}, context=_ctx(mgr))
        assert "Missing 'uri'" in no_uri.error
        assert mgr.read_resource_calls == []
        args = {"server": "unity", "uri": "unity://a"}
        mgr._content = ValueError("Invalid resource URI: unity://a")
        invalid = await tool.execute(args, context=_ctx(mgr))
        assert invalid.error == "Invalid resource URI: unity://a"
        mgr._content = RuntimeError("Unknown resource")
        failed = await tool.execute(args, context=_ctx(mgr))
        assert failed.error == "MCP resource read failed: Unknown resource"
        bare = await tool.execute(args, context=None)
        assert "MCP is not available" in bare.error


class TestMcpConnectTool:
    async def test_connects_stdio_and_summarizes_tools(self):
        info = _ConnInfo(tools=[{"name": "read"}, {"name": "write"}])
        mgr = _FakeManager(connect_result=info)
        result = await MCPConnectTool().execute(
            {"name": "fs", "command": "fs-server", "args": ["--root", "/"]},
            context=_ctx(mgr),
        )
        assert result.exit_code == 0
        assert result.output == "Connected to fs (2 tools available): read, write"
        cfg = mgr.connect_calls[0]
        assert cfg.name == "fs"
        assert cfg.command == "fs-server"
        assert cfg.args == ["--root", "/"]
        # transport inferred from command presence
        assert cfg.transport == "stdio"

    async def test_transport_inferred_streamable_http_when_only_url(self):
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        await MCPConnectTool().execute(
            {"name": "remote", "url": "http://h/mcp"}, context=_ctx(mgr)
        )
        assert mgr.connect_calls[0].transport == "streamable_http"

    async def test_headers_are_passed_to_the_connection(self):
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        auth = {"Authorization": "Bearer t0ken"}
        await MCPConnectTool().execute(
            {"name": "remote", "url": "http://h/mcp", "headers": auth},
            context=_ctx(mgr),
        )
        assert mgr.connect_calls[0].headers == auth
        await MCPConnectTool().execute(
            {"name": "other", "url": "http://h/mcp"}, context=_ctx(mgr)
        )
        assert mgr.connect_calls[1].headers == {}

    async def test_explicit_transport_preserved(self):
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        await MCPConnectTool().execute(
            {"name": "s", "transport": "sse", "url": "http://h/sse"},
            context=_ctx(mgr),
        )
        assert mgr.connect_calls[0].transport == "sse"

    async def test_string_args_split_into_list(self):
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        await MCPConnectTool().execute(
            {"name": "s", "command": "c", "args": "--a --b"}, context=_ctx(mgr)
        )
        assert mgr.connect_calls[0].args == ["--a", "--b"]

    async def test_missing_name_rejected(self):
        mgr = _FakeManager()
        result = await MCPConnectTool().execute({"command": "c"}, context=_ctx(mgr))
        assert result.error == "Missing 'name' argument. Give this server a name."
        assert mgr.connect_calls == []

    async def test_missing_command_and_url_rejected(self):
        mgr = _FakeManager()
        result = await MCPConnectTool().execute({"name": "s"}, context=_ctx(mgr))
        assert result.error == (
            "No registered MCP server named 's'. Provide either 'command' "
            "(for stdio) or 'url' (for HTTP transports)."
        )
        assert mgr.connect_calls == []

    async def test_registry_name_connects_with_env_vars_expanded(
        self, monkeypatch, tmp_path
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("KT_UT_SANDBOX_TOKEN", "s3cret")
        (tmp_path / "mcp_servers.yaml").write_text(
            "- name: sandbox\n"
            "  transport: streamable_http\n"
            "  url: http://h/mcp\n"
            "  headers:\n"
            "    Authorization: Bearer ${KT_UT_SANDBOX_TOKEN}\n",
            encoding="utf-8",
        )
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[{"name": "run"}]))
        result = await MCPConnectTool().execute({"name": "sandbox"}, context=_ctx(mgr))
        assert result.output == "Connected to sandbox (1 tools available): run"
        sent = mgr.connect_calls[0]
        assert sent.transport == "streamable_http"
        assert sent.headers == {"Authorization": "Bearer s3cret"}

    async def test_registry_name_with_unset_env_var_is_a_clear_error(
        self, monkeypatch, tmp_path
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        monkeypatch.delenv("KT_UT_SANDBOX_TOKEN", raising=False)
        (tmp_path / "mcp_servers.yaml").write_text(
            "- name: sandbox\n"
            "  url: http://h/mcp\n"
            "  transport: streamable_http\n"
            "  headers: {Authorization: 'Bearer ${KT_UT_SANDBOX_TOKEN}'}\n",
            encoding="utf-8",
        )
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        result = await MCPConnectTool().execute({"name": "sandbox"}, context=_ctx(mgr))
        assert result.error == (
            "environment variable KT_UT_SANDBOX_TOKEN is not set "
            "(used in headers of server sandbox)"
        )
        assert mgr.connect_calls == []

    async def test_inline_definition_is_not_env_expanded(self, monkeypatch):
        monkeypatch.setenv("KT_UT_SECRET", "s3cret")
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        await MCPConnectTool().execute(
            {
                "name": "x",
                "url": "http://h/mcp?k=${KT_UT_SECRET}",
                "headers": {"A": "${KT_UT_SECRET}"},
            },
            context=_ctx(mgr),
        )
        sent = mgr.connect_calls[0]
        assert sent.url == "http://h/mcp?k=${KT_UT_SECRET}"
        assert sent.headers == {"A": "${KT_UT_SECRET}"}

    async def test_non_numeric_timeout_rejected(self):
        mgr = _FakeManager()
        result = await MCPConnectTool().execute(
            {"name": "s", "command": "c", "connect_timeout": "soon"},
            context=_ctx(mgr),
        )
        assert result.error == "'connect_timeout' must be a number if provided."
        assert mgr.connect_calls == []

    async def test_numeric_timeout_passed_through(self):
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        await MCPConnectTool().execute(
            {"name": "s", "command": "c", "connect_timeout": "12.5"},
            context=_ctx(mgr),
        )
        assert mgr.connect_calls[0].connect_timeout == 12.5

    async def test_empty_timeout_string_becomes_none(self):
        mgr = _FakeManager(connect_result=_ConnInfo(tools=[]))
        await MCPConnectTool().execute(
            {"name": "s", "command": "c", "connect_timeout": ""},
            context=_ctx(mgr),
        )
        assert mgr.connect_calls[0].connect_timeout is None

    async def test_more_than_ten_tools_summary_truncated(self):
        info = _ConnInfo(tools=[{"name": f"t{i}"} for i in range(13)])
        mgr = _FakeManager(connect_result=info)
        result = await MCPConnectTool().execute(
            {"name": "big", "command": "c"}, context=_ctx(mgr)
        )
        assert result.output == (
            "Connected to big (13 tools available): "
            "t0, t1, t2, t3, t4, t5, t6, t7, t8, t9, ... (3 more)"
        )

    async def test_import_error_gives_install_hint(self):
        mgr = _FakeManager(connect_result=ImportError("no mcp"))
        result = await MCPConnectTool().execute(
            {"name": "s", "command": "c"}, context=_ctx(mgr)
        )
        assert result.error == "MCP SDK not installed. Install with: pip install mcp"

    async def test_connect_failure_wrapped(self):
        mgr = _FakeManager(connect_result=RuntimeError("refused"))
        result = await MCPConnectTool().execute(
            {"name": "s", "command": "c"}, context=_ctx(mgr)
        )
        assert result.error == "Failed to connect to s: refused"

    async def test_typed_connect_failure_is_shown_once(self):
        mgr = _FakeManager(
            connect_result=MCPConnectionError(
                "MCP server s: HTTP 401 Unauthorized from http://h/mcp; "
                "check the headers/token"
            )
        )
        result = await MCPConnectTool().execute(
            {"name": "s", "url": "http://h/mcp"}, context=_ctx(mgr)
        )
        assert result.error == (
            "MCP server s: HTTP 401 Unauthorized from http://h/mcp; "
            "check the headers/token"
        )

    async def test_no_manager_returns_error(self):
        result = await MCPConnectTool().execute(
            {"name": "s", "command": "c"}, context=None
        )
        assert "MCP is not available" in result.error


# ---------------------------------------------------------------------------
# mcp_disconnect
# ---------------------------------------------------------------------------


class TestMcpDisconnectTool:
    async def test_disconnect_by_server_arg(self):
        mgr = _FakeManager()
        result = await MCPDisconnectTool().execute({"server": "fs"}, context=_ctx(mgr))
        assert result.output == "Disconnected from fs"
        assert result.exit_code == 0
        assert mgr.disconnect_calls == ["fs"]

    async def test_disconnect_by_name_alias(self):
        mgr = _FakeManager()
        result = await MCPDisconnectTool().execute({"name": "fs"}, context=_ctx(mgr))
        assert result.output == "Disconnected from fs"
        assert mgr.disconnect_calls == ["fs"]

    async def test_server_arg_wins_over_name(self):
        mgr = _FakeManager()
        await MCPDisconnectTool().execute(
            {"server": "primary", "name": "secondary"}, context=_ctx(mgr)
        )
        assert mgr.disconnect_calls == ["primary"]

    async def test_missing_identifier_rejected(self):
        mgr = _FakeManager()
        result = await MCPDisconnectTool().execute({}, context=_ctx(mgr))
        assert result.error == "Missing 'server' or 'name' argument."
        assert mgr.disconnect_calls == []

    async def test_unknown_server_returns_error(self):
        mgr = _FakeManager()
        mgr.disconnect_return = False
        result = await MCPDisconnectTool().execute(
            {"server": "ghost"}, context=_ctx(mgr)
        )
        assert result.error == "Server not found: ghost"

    async def test_no_manager_returns_error(self):
        result = await MCPDisconnectTool().execute({"server": "fs"}, context=None)
        assert "MCP is not available" in result.error


class _StatefulManager(_FakeManager):
    """Fake manager whose connect/disconnect update list_servers()."""

    def __init__(self):
        super().__init__()
        self._servers = []

    async def connect(self, config):
        self.connect_calls.append(config)
        entry = {
            "name": config.name,
            "transport": config.transport,
            "status": "connected",
            "error": "",
            "instructions": "Server intro",
            "tools": [{"name": "t1", "description": "Tool one"}],
        }
        self._servers.append(entry)
        return types.SimpleNamespace(tools=entry["tools"])

    async def disconnect(self, name):
        self.disconnect_calls.append(name)
        if not any(s["name"] == name for s in self._servers):
            return False
        self._servers = [s for s in self._servers if s["name"] != name]
        return True


class _PromptAgent:
    def __init__(self, manager, mode="compact"):
        self._mcp_manager = manager
        self.config = types.SimpleNamespace(mcp_tool_listing=mode)
        self._managed_prompt_sections = {}
        self.calls = []

    def _inject_mcp_tools_into_prompt(self):
        inject_mcp_tools_into_prompt(self)

    def set_system_prompt_section(self, owner, content):
        self.calls.append((owner, content))
        if content:
            self._managed_prompt_sections[owner] = content
        else:
            self._managed_prompt_sections.pop(owner, None)


class TestMcpPromptSync:
    async def test_connect_and_disconnect_refresh_compact_prompt(self):
        mgr = _StatefulManager()
        agent = _PromptAgent(mgr)
        ctx = _FakeContext(agent)
        connected = await MCPConnectTool().execute(
            {"name": "fs", "command": "fs-server"}, context=ctx
        )
        assert connected.error is None
        section = agent._managed_prompt_sections["mcp"]
        assert "- fs — Server intro" in section
        assert "mcp_list(" in section
        assert "**t1**" not in section
        assert "Tool one" not in section

        disconnected = await MCPDisconnectTool().execute({"server": "fs"}, context=ctx)
        assert disconnected.error is None
        assert "mcp" not in agent._managed_prompt_sections
        assert agent.calls[-1] == ("mcp", "")

    async def test_full_mode_sync_includes_tool_details(self):
        mgr = _StatefulManager()
        agent = _PromptAgent(mgr, mode="full")
        await MCPConnectTool().execute(
            {"name": "fs", "command": "fs-server"}, context=_FakeContext(agent)
        )
        section = agent._managed_prompt_sections["mcp"]
        assert "### Server: fs" in section
        assert "**t1**" in section


# ---------------------------------------------------------------------------
# Tool metadata / schema declarations
# ---------------------------------------------------------------------------


_META_TOOLS = (
    MCPListTool,
    MCPCallTool,
    MCPListResourcesTool,
    MCPReadResourceTool,
    MCPConnectTool,
    MCPDisconnectTool,
)


class TestToolMetadata:
    def test_all_meta_tools_are_direct_mode(self):
        from kohakuterrarium.modules.tool.base import ExecutionMode

        for cls in _META_TOOLS:
            assert cls().execution_mode == ExecutionMode.DIRECT

    def test_all_meta_tools_need_context(self):
        for cls in _META_TOOLS:
            assert cls().needs_context is True

    def test_tool_names_match_the_documented_meta_tool_surface(self):
        assert MCPListTool().tool_name == "mcp_list"
        assert MCPCallTool().tool_name == "mcp_call"
        assert MCPListResourcesTool().tool_name == "mcp_list_resources"
        assert MCPReadResourceTool().tool_name == "mcp_read_resource"
        assert MCPConnectTool().tool_name == "mcp_connect"
        assert MCPDisconnectTool().tool_name == "mcp_disconnect"

    def test_descriptions_are_nonempty_one_liners(self):
        for cls in _META_TOOLS:
            desc = cls().description
            assert desc and "\n" not in desc

    def test_mcp_call_schema_requires_server_and_tool(self):
        schema = MCPCallTool().get_parameters_schema()
        assert schema["required"] == ["server", "tool"]
        assert set(schema["properties"]) == {"server", "tool", "args"}

    def test_mcp_connect_schema_requires_name(self):
        schema = MCPConnectTool().get_parameters_schema()
        assert schema["required"] == ["name"]
        # the full stdio + HTTP transport surface is declared
        assert {
            "name",
            "transport",
            "command",
            "args",
            "url",
            "env",
            "connect_timeout",
        } <= set(schema["properties"])

    def test_mcp_list_schema_matches_builtin_schema_and_arguments(self):
        schema = MCPListTool().get_parameters_schema()
        assert set(schema["properties"]) == {
            "server",
            "tool",
            "query",
            "offset",
            "limit",
        }
        assert "required" not in schema
        assert schema == _BUILTIN_SCHEMAS["mcp_list"]

    def test_resource_tool_schemas_match_builtin_schemas(self):
        listing = MCPListResourcesTool().get_parameters_schema()
        assert listing["required"] == ["server"]
        assert listing == _BUILTIN_SCHEMAS["mcp_list_resources"]
        read = MCPReadResourceTool().get_parameters_schema()
        assert read["required"] == ["server", "uri"]
        assert read == _BUILTIN_SCHEMAS["mcp_read_resource"]

    def test_mcp_disconnect_schema_accepts_server_and_name(self):
        schema = MCPDisconnectTool().get_parameters_schema()
        assert set(schema["properties"]) == {"server", "name"}
