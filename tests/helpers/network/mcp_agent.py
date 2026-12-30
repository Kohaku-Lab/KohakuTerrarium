"""An agent outside KT that speaks MCP, with whichever version of ``mcp`` is installed."""

from contextlib import asynccontextmanager

import httpx
import mcp
from mcp.client import streamable_http
from pydantic import BaseModel

from kohakuterrarium.mcp import sdk
from kohakuterrarium.utils.deferred import load

# The error that the SDK raises for an answer that says no.
ProtocolError = load(
    "mcp.shared.exceptions:" + ("McpError" if sdk.IS_FIRST else "MCPError")
)
# For the source of a small server that a test runs as a program.
_MODULE, _CLASS = sdk.SMALL_SERVER.split(":")
SMALL_SERVER_IMPORT = f"""\
from {_MODULE} import {_CLASS} as FastMCP
from {_MODULE}.exceptions import ToolError"""


def protocol_error(code: int, message: str) -> Exception:
    error = sdk.types.ErrorData(code=code, message=message)
    if sdk.IS_FIRST:
        return ProtocolError(error)
    return ProtocolError.from_error_data(error)


class _Named:
    """A protocol object whose fields are called as on the wire."""

    def __init__(self, item):
        self._item = item

    def __getattr__(self, name):
        value = sdk.field(self._item, name)
        if isinstance(value, list):
            return [_named(one) for one in value]
        return _named(value)


def _named(value):
    return _Named(value) if isinstance(value, BaseModel) else value


class ClientSession(mcp.ClientSession):
    """The SDK's, with answers whose fields are called as on the wire."""

    async def call_tool(self, *args, **kwargs):
        return _named(await super().call_tool(*args, **kwargs))

    async def list_tools(self, *args, **kwargs):
        return _named(await super().list_tools(*args, **kwargs))


class _Across(sdk.http.AsyncBaseTransport):
    """Sends the requests of the SDK's client through a transport of ``httpx``."""

    def __init__(self, transport):
        self._transport = transport

    async def handle_async_request(self, request):
        sent = httpx.Request(
            request.method,
            str(request.url),
            headers=request.headers.raw,
            content=await request.aread(),
        )
        try:
            answer = await self._transport.handle_async_request(sent)
            body = await answer.aread()
        except httpx.TransportError as error:
            kind = getattr(sdk.http, type(error).__name__)
            raise kind(str(error), request=request) from error
        headers = [
            (name, value)
            for name, value in answer.headers.raw
            if name.lower() not in (b"content-encoding", b"content-length")
        ]
        return sdk.http.Response(answer.status_code, headers=headers, content=body)


def client(transport=None, **options):
    """A client as the SDK takes one; ``transport`` is one of ``httpx``."""
    if transport is not None:
        same = isinstance(transport, sdk.http.AsyncBaseTransport)
        options["transport"] = transport if same else _Across(transport)
    return sdk.http.AsyncClient(**options)


@asynccontextmanager
async def streamable_http_client(address, http_client):
    """The SDK's, with three streams also from 2.x."""
    opened = streamable_http.streamable_http_client(address, http_client=http_client)
    async with opened as (read, write, *_):
        yield read, write, None
