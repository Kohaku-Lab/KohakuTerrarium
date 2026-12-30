"""``mcp/tools.py`` where the journey in ``tests/integration/creature/test_mcp.py`` does not
reach: long lists and texts, what is handed to the manager, failures by their kind."""

from types import SimpleNamespace

import pytest
from mcp.types import ReadResourceResult
from pydantic import ValidationError

from kohakuterrarium.errors import MCPConnectionError
from kohakuterrarium.llm.tools.schemas import _BUILTIN_SCHEMAS
from kohakuterrarium.mcp.client import FIRST_START_SECONDS
from kohakuterrarium.mcp.listing import MAX_LINE_CHARS
from kohakuterrarium.mcp.tools import (
    MCPCallTool,
    MCPConnectTool,
    MCPListResourcesTool,
    MCPListTool,
    MCPReadResourceTool,
)


class _Manager:
    """Stand-in for ``MCPClientManager``: answers, or raises, what it was given."""

    def __init__(self, *servers, answer=None):
        self.servers = list(servers)
        self.answer = answer
        self.connected = []

    def list_servers(self):
        return self.servers

    def get_server_tools(self, name):
        return next(s["tools"] for s in self.servers if s["name"] == name)

    async def _answered(self, *_args):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    call_tool = list_resources = read_resource = _answered

    async def connect(self, config):
        self.connected.append(config)
        return await self._answered()


def _server(name, tools=(), **fields):
    entry = {"transport": "stdio", "status": "connected", "error": ""}
    return entry | {"name": name, "tools": list(tools), "instructions": ""} | fields


async def _run(tool, manager, /, **args):
    agent = SimpleNamespace(_mcp_manager=manager)
    return await tool().execute(args, context=SimpleNamespace(agent=agent))


class TestList:
    async def test_the_overview_stays_small_whatever_the_servers_say(self):
        tools = [{"name": f"demo_{i}", "description": "x" * 2000} for i in range(100)]
        manager = _Manager(
            _server("demo", tools, instructions="Filesystem server\nsecond line"),
            _server("bad", status="error", error="connection\nrefused"),
        )
        result = await _run(MCPListTool, manager)
        assert result.output == (
            "Connected MCP servers:\n"
            "\n"
            "  demo (stdio, connected, 100 tools)\n"
            "    Filesystem server\n"
            "\n"
            "  bad (stdio, error, 0 tools)\n"
            "    Error: connection refused\n"
            "\n"
            "Total: 2 servers, showing 1-2.\n"
            "Use mcp_list(server=<name>) for tools, mcp_list(query=<words>) to search, "
            "or mcp_list(server=<name>, tool=<tool>) to inspect one."
        )

    @pytest.mark.parametrize("args", [{}, {"server": "s00"}, {"query": "common"}])
    @pytest.mark.parametrize(
        ("page", "shown", "following"),
        [
            ({"limit": 10}, range(0, 10), "offset=10 limit=10"),
            ({}, range(0, 50), "offset=50 limit=50"),
            ({"offset": 50, "limit": 10}, range(50, 60), None),
        ],
        ids=["asked", "first", "last"],
    )
    async def test_every_list_comes_in_pages(self, args, page, shown, following):
        tools = [{"name": f"t{i:02d}", "description": "common"} for i in range(60)]
        servers = [_server(f"s{i:02d}") for i in range(1, 60)]
        output = (
            await _run(
                MCPListTool, _Manager(_server("s00", tools), *servers), **args, **page
            )
        ).output
        mark = "t" if args else "s"
        listed = [i for i in range(60) if f" {mark}{i:02d} " in output]
        assert listed == list(shown)
        assert f"Total: 60 {'tools' if args else 'servers'}, showing " in output
        assert f"showing {shown[0] + 1}-{shown[-1] + 1}." in output
        assert ("Next page:" in output) is (following is not None)
        assert f"Next page: {following}" in output or following is None

    async def test_a_page_behind_the_last_hit_says_so(self):
        manager = _Manager(_server("fs", [{"name": "read"}]))
        result = await _run(MCPListTool, manager, query="read", offset=100)
        assert "Total: 1 tools, showing 0." in result.output
        assert "offset 100 is past the end" in result.output

    async def test_the_detail_is_whole_where_the_lists_are_short(self):
        description = "first line\nsecond line " + "x" * 1000
        properties = {
            f"p{i:02d}": {"type": "string", "description": f"Param {i} " + "w" * 300}
            for i in range(60)
        }
        tool = {
            "name": "t",
            "description": description,
            "input_schema": {"properties": properties, "required": ["p00"]},
        }
        manager = _Manager(_server("fs", [tool], instructions="z" * 5000))
        for args in ({"server": "fs"}, {"query": "line"}):
            output = (await _run(MCPListTool, manager, **args)).output
            assert "first line second line" in output
            assert all(len(line) <= MAX_LINE_CHARS for line in output.splitlines())

        detail = await _run(MCPListTool, manager, server="fs", tool="t", limit=5)
        head, _, rest = detail.output.partition("Parameters:\n")
        parameters, _, instructions = rest.partition("Server instructions:\n")
        assert head == f"MCP server: fs (stdio, connected)\nTool: t — {description}\n"
        assert parameters == "".join(
            f"  - p{i:02d}: string{' (required)' if not i else ''}\n"
            f"      Param {i} {'w' * 300}\n"
            for i in range(60)
        )
        assert instructions.startswith("z" * 4000 + "\n[... 1000 more characters")

    async def test_a_tool_that_says_nothing_about_itself(self):
        manager = _Manager(_server("fs", [{"name": "ping"}]))
        result = await _run(MCPListTool, manager, server="fs", tool="ping")
        assert result.output.endswith(
            "Tool: ping\nParameters:\n  (none)\nServer instructions:\n(none)"
        )


def _resource(uri, *, name="", description="", template=False):
    return {
        "uri": uri,
        "name": name,
        "description": description,
        "mime_type": "",
        "template": template,
    }


class TestResources:
    @pytest.mark.parametrize(
        ("resource", "line"),
        [
            (
                _resource("unity://a", name="a", description="Selected\n objects"),
                "  - unity://a — Selected objects",
            ),
            (_resource("unity://state", name="state"), "  - unity://state — state"),
            (
                _resource("unity://{a}\n  - unity://fake", template=True),
                "  - unity://{a} - unity://fake (template)",
            ),
            (
                _resource("unity://" + "p" * 400, description="d" * 1000),
                f"  - unity://{'p' * 400} — {'d' * (MAX_LINE_CHARS - 3)}...",
            ),
        ],
        ids=["description", "name", "line break in the address", "long"],
    )
    async def test_a_resource_is_one_line_with_its_whole_address(self, resource, line):
        manager = _Manager(answer=[resource])
        result = await _run(MCPListResourcesTool, manager, server="unity")
        assert result.output.splitlines()[3:] == [line]

    async def test_pages_with_total_and_next_offset(self):
        manager = _Manager(answer=[_resource(f"unity://r{i}") for i in range(5)])
        result = await _run(
            MCPListResourcesTool, manager, server="unity", offset=2, limit=2
        )
        assert result.output.splitlines()[1:] == [
            "Total: 5 resources, showing 3-4.",
            "",
            "  - unity://r2",
            "  - unity://r3",
            "",
            "Next page: offset=4 limit=2",
        ]


def _malformed():
    with pytest.raises(ValidationError) as invalid:
        ReadResourceResult.model_validate({"contents": "nope"})
    return invalid.value


_TYPED = MCPConnectionError("MCP server s: HTTP 401 Unauthorized")


@pytest.mark.parametrize(
    ("tool", "error", "said"),
    [
        (MCPCallTool, ValueError("tool not found"), "tool not found"),
        (MCPCallTool, RuntimeError("boom"), "MCP call failed: boom"),
        (MCPListResourcesTool, ValueError("no resources"), "no resources"),
        (MCPListResourcesTool, _malformed(), "MCP resource list failed: "),
        (MCPReadResourceTool, _malformed(), "MCP resource read failed: "),
        (MCPConnectTool, _TYPED, "MCP server s: HTTP 401 Unauthorized"),
        (MCPConnectTool, RuntimeError("no"), "Failed to connect to s: no"),
        (MCPConnectTool, ImportError("no mcp"), "MCP cannot be used here: no mcp"),
    ],
    ids=[
        "call refused",
        "call failed",
        "list refused",
        "list malformed",
        "read malformed",
        "connect typed",
        "connect failed",
        "no sdk",
    ],
)
async def test_a_failure_says_which_kind_it_is(tool, error, said):
    args = {"server": "s", "tool": "t", "uri": "u://a", "name": "s", "command": "c"}
    result = await _run(tool, _Manager(answer=error), **args)
    assert result.output == ""
    assert result.error.startswith(said)


# A program that nobody gave a time may download itself first.
LONG = FIRST_START_SECONDS


class TestConnect:
    @pytest.mark.parametrize(
        ("args", "field", "value"),
        [
            ({"command": "c"}, "transport", "stdio"),
            ({"url": "http://h"}, "transport", "streamable_http"),
            ({"url": "http://h", "transport": "sse"}, "transport", "sse"),
            ({"command": "c", "args": "--a --b"}, "args", ["--a", "--b"]),
            ({"command": "c", "connect_timeout": "12.5"}, "connect_timeout", 12.5),
            ({"command": "c", "connect_timeout": ""}, "connect_timeout", LONG),
            (
                {"url": "http://h/?k=${KT_UT_SECRET}"},
                "url",
                "http://h/?k=${KT_UT_SECRET}",
            ),
            (
                {"url": "http://h", "headers": {"A": "${KT_UT_SECRET}"}},
                "headers",
                {"A": "${KT_UT_SECRET}"},
            ),
        ],
        ids=[
            "program",
            "address",
            "named transport",
            "arguments as text",
            "time limit as text",
            "no time limit",
            "variable in the address",
            "variable in a header",
        ],
    )
    async def test_what_the_model_defines(self, monkeypatch, args, field, value):
        monkeypatch.setenv("KT_UT_SECRET", "s3cret")
        manager = _Manager(answer=SimpleNamespace(tools=[]))
        await _run(MCPConnectTool, manager, name="s", **args)
        assert getattr(manager.connected[0], field) == value

    async def test_it_says_which_tools_there_are(self):
        tools = [{"name": f"t{i}"} for i in range(13)]
        manager = _Manager(answer=SimpleNamespace(tools=tools))
        result = await _run(MCPConnectTool, manager, name="big", command="c")
        assert result.output == (
            "Connected to big, 13 tools: "
            "t0, t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12"
        )


@pytest.mark.parametrize(
    "tool", [MCPListTool, MCPListResourcesTool, MCPReadResourceTool]
)
def test_the_schema_of_the_tool_is_the_one_providers_get(tool):
    assert tool().get_parameters_schema() == _BUILTIN_SCHEMAS[tool().tool_name]
