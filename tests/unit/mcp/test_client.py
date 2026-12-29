"""``mcp/client.py`` where the journey in ``tests/integration/creature/test_mcp.py`` does not
reach: entries of the registry, slow, silent and odd servers. The SDK's session and
transports are stand-ins; the results they give are the SDK's own types."""

import asyncio
import re
from types import SimpleNamespace

import anyio
import httpx
import pytest
from mcp.shared.exceptions import McpError
from mcp.types import (
    BlobResourceContents,
    ErrorData,
    ListResourcesResult,
    ListResourceTemplatesResult,
    ReadResourceResult,
    Resource,
    ResourceTemplate,
    TextResourceContents,
)

from kohakuterrarium.errors import (
    MCPConfigError,
    MCPConnectionError,
    MCPTimeoutError,
    MCPToolError,
)
from kohakuterrarium.mcp.client import MCPClientManager, MCPServerConfig

METHOD_NOT_FOUND = McpError(ErrorData(code=-32601, message="Method not found"))
BROKE = McpError(ErrorData(code=-32603, message="broke"))
WITH_RESOURCES = SimpleNamespace(capabilities=SimpleNamespace(resources=object()))


def _tool(name, description="", schema=None):
    return SimpleNamespace(name=name, description=description, inputSchema=schema or {})


def _answer(value):
    if isinstance(value, Exception):
        raise value
    return value


class _Session:
    """Stand-in for ``mcp.ClientSession``; an exception given as an answer is raised."""

    def __init__(self, *, init=None, tools=(), result=None, silent=False, close=None):
        self.init, self.tools, self.result = init, tools, result
        self.silent, self.close_error = silent, close
        self.asked = asyncio.Event()
        self.pages = [ListResourcesResult(resources=[])]
        self.templates, self.contents = [], []
        self.calls, self.cursors, self.reads = [], [], []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        _answer(self.close_error)

    async def initialize(self):
        self.asked.set()
        if self.silent:
            await asyncio.Event().wait()
        return self.init

    async def list_tools(self, cursor=None):
        return SimpleNamespace(tools=_answer(self.tools), nextCursor=None)

    async def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        return _answer(self.result)

    async def list_resources(self, cursor=None):
        self.cursors.append(cursor)
        return self.pages[min(len(self.cursors), len(self.pages)) - 1]

    async def list_resource_templates(self, cursor=None):
        return ListResourceTemplatesResult(resourceTemplates=_answer(self.templates))

    async def read_resource(self, uri):
        self.reads.append(str(uri))
        return ReadResourceResult(contents=self.contents)


class _Transport:
    """Stand-in for the SDK's transports; over HTTP it posts one handshake request."""

    def __init__(self, *, close=None):
        self.close_error = close
        self.closed = False
        self.opened_with = {}

    def __call__(self, target, **options):
        self.opened_with = {"target": target, **options}
        return self

    async def __aenter__(self):
        if factory := self.opened_with.get("httpx_client_factory"):
            async with factory() as client:
                await client.post(self.opened_with["target"], json={})
        return "read", "write"

    async def __aexit__(self, *exc):
        self.closed = True
        _answer(self.close_error)


@pytest.fixture
def sdk(monkeypatch):
    """Put sessions (one per connection) and a transport in place of the SDK's."""

    def install(*sessions, transport=None):
        transport = transport or _Transport()
        waiting = list(sessions)
        monkeypatch.setattr("mcp.ClientSession", lambda r, w, **_: waiting.pop(0))
        for name in (
            "stdio.stdio_client",
            "sse.sse_client",
            "streamable_http.streamablehttp_client",
        ):
            monkeypatch.setattr(f"mcp.client.{name}", transport)
        return transport

    async def accepted(self, request, **kwargs):
        return httpx.Response(202, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", accepted)
    return install


async def _connected(**config):
    manager = MCPClientManager()
    await manager.connect(MCPServerConfig(**{"name": "srv", "command": "c"} | config))
    return manager


class TestFromEntry:
    def test_variables_are_expanded_in_every_field_of_a_copy(self, monkeypatch):
        monkeypatch.setenv("KT_UT_TOKEN", "s3cret")
        monkeypatch.delenv("KT_UT_PORT", raising=False)
        entry = {
            "name": "sandbox",
            "transport": "streamable_http",
            "command": "run-${KT_UT_TOKEN}",
            "args": ["--key", "${KT_UT_TOKEN}"],
            "env": {"API_KEY": "${KT_UT_TOKEN}"},
            "url": "http://h:${KT_UT_PORT:8000}/mcp",
            "headers": {"Authorization": "Bearer ${KT_UT_TOKEN}"},
            "connect_timeout": "15",
            "description": "not a connection field",
        }
        assert MCPServerConfig.from_entry(entry) == MCPServerConfig(
            name="sandbox",
            transport="streamable_http",
            command="run-s3cret",
            args=["--key", "s3cret"],
            env={"API_KEY": "s3cret"},
            url="http://h:8000/mcp",
            headers={"Authorization": "Bearer s3cret"},
            connect_timeout=15.0,
        )
        assert entry["headers"] == {"Authorization": "Bearer ${KT_UT_TOKEN}"}

        plain = MCPServerConfig.from_entry(entry, expand_env=False)
        assert plain.args == ["--key", "${KT_UT_TOKEN}"]
        assert plain.headers == entry["headers"]

    def test_every_unset_variable_is_named(self, monkeypatch):
        monkeypatch.delenv("KT_UT_A", raising=False)
        monkeypatch.delenv("KT_UT_B", raising=False)
        with pytest.raises(MCPConfigError) as caught:
            MCPServerConfig.from_entry(
                {"name": "x", "args": ["${KT_UT_A}", "${KT_UT_B}"]}
            )
        assert str(caught.value) == (
            "environment variables KT_UT_A, KT_UT_B are not set "
            "(used in args of server x)"
        )

    def test_null_fields_take_defaults(self):
        entry = {"name": "x", "transport": None, "args": None, "headers": None}
        assert MCPServerConfig.from_entry(entry) == MCPServerConfig(name="x")

    @pytest.mark.parametrize(
        ("field", "value", "said"),
        [
            ("args", "--a", "args of server x must be a list"),
            ("headers", ["A: b"], "headers of server x must be"),
            ("connect_timeout", "soon", "connect_timeout of server x"),
        ],
    )
    def test_bad_shapes_are_rejected(self, field, value, said):
        with pytest.raises(MCPConfigError, match=said):
            MCPServerConfig.from_entry({"name": "x", field: value})


class TestConnect:
    async def test_a_program_gets_its_arguments_and_no_key_it_does_not_name(
        self, sdk, monkeypatch
    ):
        monkeypatch.setenv("HTTPS_PROXY", "http://proxy:1")
        monkeypatch.setenv("OPENAI_API_KEY", "not for it")
        monkeypatch.setenv("KT_SOMETHING", "not for it")
        transport = sdk(_Session())
        await _connected(command="mytool", args=["--flag"], env={"TOKEN": "abc"})
        started = transport.opened_with["target"]
        assert (started.command, started.args) == ("mytool", ["--flag"])
        given = {key.upper(): value for key, value in started.env.items()}
        assert (given["TOKEN"], given["HTTPS_PROXY"]) == ("abc", "http://proxy:1")
        assert "not for it" not in given.values()

    @pytest.mark.parametrize(
        "init", [None, SimpleNamespace(instructions=None), SimpleNamespace()]
    )
    async def test_a_server_that_says_little_is_connected(self, sdk, init):
        sdk(_Session(init=init, tools=[_tool("add", description=None)]))
        manager = await _connected()
        assert manager.list_servers() == [
            {
                "name": "srv",
                "transport": "stdio",
                "status": "connected",
                "error": "",
                "instructions": "",
                "has_resources": False,
                "tools": [
                    {
                        "name": "add",
                        "description": "",
                        "input_schema": {},
                        "read_only": False,
                    }
                ],
                "wrote": "",
            }
        ]

    @pytest.mark.parametrize(
        ("config", "said"),
        [
            ({}, "; it wrote nothing so far"),
            (
                {"transport": "streamable_http", "url": "http://h/mcp"},
                "; last HTTP response was 202 Accepted for POST http://h/mcp",
            ),
        ],
        ids=["program", "address"],
    )
    async def test_a_silent_server_ends_at_the_time_limit(
        self, sdk, config, said, monkeypatch
    ):
        session = _Session(silent=True)
        transport = sdk(session)
        manager = MCPClientManager()
        config = MCPServerConfig(name="slow", command="c", connect_timeout=30, **config)
        loop, ahead = asyncio.get_running_loop(), 0
        now = loop.time
        monkeypatch.setattr(loop, "time", lambda: now() + ahead)
        seen = set()

        async def look():
            while True:
                seen.update((s["status"], s["error"]) for s in manager.list_servers())
                await asyncio.sleep(0)

        looking = asyncio.create_task(look())
        connecting = asyncio.create_task(manager.connect(config))
        # The time runs out once the server has been asked.
        await session.asked.wait()
        ahead = 30
        with pytest.raises(MCPTimeoutError) as caught:
            await connecting
        looking.cancel()
        # Fault: the page says that it failed before it can say why.
        assert ("error", "") not in seen
        message = f"MCP server slow: timed out after 30s{said}"
        assert str(caught.value) == message
        assert [(s["status"], s["error"]) for s in manager.list_servers()] == [
            ("error", message)
        ]
        assert transport.closed

    async def test_a_cancelled_connect_closes_the_transport(self, sdk):
        session = _Session(silent=True)
        transport = sdk(session)
        manager = MCPClientManager()
        config = MCPServerConfig(name="srv", command="c", connect_timeout=10)
        task = asyncio.create_task(manager.connect(config))
        await asyncio.wait_for(session.asked.wait(), 30)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert transport.closed
        [server] = manager.list_servers()
        assert server["status"] == "error" and "broken off" in server["error"]

    @pytest.mark.parametrize(
        "broken", ["session", "transport"], ids=["session", "transport"]
    )
    async def test_an_error_while_closing_does_not_keep_the_server(self, sdk, broken):
        error = RuntimeError("close failed")
        transport = sdk(
            _Session(close=error if broken == "session" else None),
            transport=_Transport(close=error if broken == "transport" else None),
        )
        manager = await _connected()
        assert await manager.disconnect("srv") is True
        assert transport.closed
        assert manager.servers == {}


class TestCallTool:
    @pytest.mark.parametrize(
        ("content", "is_error", "text"),
        [
            ([{"text": "one"}, {"text": "two"}], False, "one\ntwo"),
            (
                [{"text": "head"}, {"data": "MTIzNDU="}],
                False,
                r"head\n\[binary data, 5 bytes, saved to \S+\]",
            ),
            ([{"link": 1}], False, r"namespace\(link=1\)"),
            ([], False, r"\(no output\)"),
            ([{"text": "bad input"}], True, "bad input"),
        ],
        ids=["lines", "binary", "unknown", "empty", "error"],
    )
    async def test_a_result_becomes_text(self, sdk, content, is_error, text):
        result = SimpleNamespace(
            content=[SimpleNamespace(**part) for part in content], isError=is_error
        )
        session = _Session(tools=[_tool("t")], result=result)
        sdk(session)
        manager = await _connected()
        try:
            told = await manager.call_tool("srv", "t", {"k": 1})
        except MCPToolError as e:
            assert is_error
            told = str(e)
        assert re.fullmatch(text, told)
        assert await manager.call_tool_result("srv", "t", {"k": 1}) is result
        assert session.calls == [("t", {"k": 1})] * 2

    async def test_calls_that_find_the_server_ended_start_it_once(self, sdk):
        ended = _Session(tools=[_tool("t")], result=anyio.ClosedResourceError())
        back = SimpleNamespace(content=[SimpleNamespace(text="back")], isError=False)
        again = _Session(tools=[_tool("t")], result=back)
        sdk(ended, again)
        manager = await _connected()
        calls = [manager.call_tool("srv", "t", {}) for _ in range(2)]
        assert await asyncio.gather(*calls) == ["back", "back"]
        assert (len(ended.calls), len(again.calls)) == (2, 2)

    async def test_a_program_that_was_asked_may_remember_it(self, sdk):
        """Fault: a restart by itself ends a server that keeps what a tool did, or waits
        for one that nobody has used."""
        done = SimpleNamespace(content=[SimpleNamespace(text="noted")], isError=False)
        sdk(_Session(tools=[_tool("t")], result=done))
        manager = await _connected()
        assert manager.used_programs == set()
        await manager.call_tool("srv", "t", {})
        assert manager.used_programs == {"srv"}
        await manager.disconnect("srv")
        assert manager.used_programs == set()


class TestResources:
    async def test_lists_every_page_then_templates(self, sdk):
        selection = Resource(
            uri="unity://selection",
            name="selection",
            description="Selected objects",
            mimeType="application/json",
        )
        session = _Session(init=WITH_RESOURCES)
        session.pages = [
            ListResourcesResult(resources=[selection], nextCursor="p2"),
            ListResourcesResult(
                resources=[Resource(uri="unity://state", name="state")]
            ),
        ]
        session.templates = [
            ResourceTemplate(uriTemplate="unity://object/{id}", name="obj")
        ]
        sdk(session)
        manager = await _connected()
        assert session.cursors == [], "connecting does not fetch resources"
        listed = await manager.list_resources("srv")
        assert listed[0] == {
            "uri": "unity://selection",
            "name": "selection",
            "description": "Selected objects",
            "mime_type": "application/json",
            "template": False,
        }
        assert [(r["uri"], r["mime_type"], r["template"]) for r in listed[1:]] == [
            ("unity://state", "", False),
            ("unity://object/{id}", "", True),
        ]
        assert session.cursors == [None, "p2"]

    async def test_repeated_cursor_ends_the_listing(self, sdk):
        session = _Session(init=WITH_RESOURCES)
        only = Resource(uri="unity://a", name="a")
        session.pages = [ListResourcesResult(resources=[only], nextCursor="same")]
        session.templates = METHOD_NOT_FOUND
        sdk(session)
        manager = await _connected()
        listed = await asyncio.wait_for(manager.list_resources("srv"), timeout=30)
        assert [r["uri"] for r in listed] == ["unity://a"]
        assert session.cursors == [None, "same"]

    async def test_other_template_errors_are_raised(self, sdk):
        session = _Session(init=WITH_RESOURCES)
        session.templates = BROKE
        sdk(session)
        manager = await _connected()
        with pytest.raises(McpError, match="broke"):
            await manager.list_resources("srv")

    async def test_read_joins_text_and_names_binary_contents(self, sdk):
        uri = "unity://a"
        session = _Session(init=WITH_RESOURCES, tools=METHOD_NOT_FOUND)
        sdk(session)
        manager = await _connected()
        assert await manager.read_resource("srv", uri) == "(empty resource)"
        session.contents = [
            TextResourceContents(uri=uri, text="hello"),
            BlobResourceContents(uri=uri, blob="AAEC", mimeType="image/png"),
            BlobResourceContents(uri=uri, blob="AA=="),
        ]
        read = await manager.read_resource("srv", uri)
        assert re.fullmatch(
            r"hello\n\[image/png, 3 bytes, saved to \S+\.png\]\n"
            r"\[binary data, 1 bytes, saved to \S+\]",
            read,
        )
        with pytest.raises(ValueError, match="Invalid resource URI: not a uri"):
            await manager.read_resource("srv", "not a uri")
        assert session.reads == [uri, uri]

    @pytest.mark.parametrize(
        ("init", "error"),
        [(None, METHOD_NOT_FOUND), (WITH_RESOURCES, BROKE)],
        ids=["nothing to offer", "broken"],
    )
    async def test_other_tool_listing_failures_fail_the_connect(self, sdk, init, error):
        sdk(_Session(init=init, tools=error))
        with pytest.raises(MCPConnectionError, match=error.error.message):
            await _connected()
