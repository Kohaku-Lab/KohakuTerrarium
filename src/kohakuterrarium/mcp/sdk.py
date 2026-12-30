"""What the library ``mcp`` spells differently in 1.x and 2.x; everything else of KT that
uses it is written so that both understand it."""

import importlib.metadata
import inspect
import re
import warnings
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any, TypeVar

from kohakuterrarium.utils.deferred import deferred_module, load


def _version() -> str:
    try:
        return importlib.metadata.version("mcp")
    except importlib.metadata.PackageNotFoundError:
        return ""


VERSION = _version()
IS_FIRST = not VERSION or int(VERSION.partition(".")[0]) < 2

# The HTTP library whose clients and errors belong to the transports.
http = deferred_module("httpx" if IS_FIRST else "httpx2")

if not IS_FIRST:
    # They hold for a protocol without a handshake, which KT does not speak as a client.
    for said in ("The roots capability is deprecated", ".* lists no scopes"):
        warnings.filterwarnings("ignore", said, UserWarning)

# The class for a server of a few functions.
SMALL_SERVER = (
    "mcp.server.fastmcp:FastMCP" if IS_FIRST else "mcp.server.mcpserver:MCPServer"
)

Scope = MutableMapping[str, Any]
Item = TypeVar("Item")

types = deferred_module("mcp.types")
_auth = deferred_module("mcp.shared.auth")
_lowlevel = deferred_module("mcp.server.lowlevel")
_jsonschema = deferred_module("jsonschema")


def field(item: Any, name: str) -> Any:
    """The field of a protocol object that is called ``name`` on the wire, or None."""
    snake = re.sub("([A-Z])", r"_\1", name).lower()
    return getattr(item, name, getattr(item, snake, None))


def made(kind: Callable[..., Item], **fields: Any) -> Item:
    """An object of the protocol, from fields that are called as on the wire."""
    return kind(**fields)


def code_of(error: BaseException | None) -> int | None:
    """The JSON-RPC code of an error of the protocol; None for any other error."""
    return getattr(getattr(error, "error", None), "code", None)


def is_over(session: Any) -> bool:
    """Whether the server of a session has ended, so that no request can reach it.

    Only 2.x needs the question: it raises the same error for a request that the server
    took with it. In 1.x sending fails.
    """
    return getattr(getattr(session, "_dispatcher", None), "_closed", False)


def newest_handshake() -> str:
    """The newest version of the protocol that begins with ``initialize``."""
    if IS_FIRST:
        return types.LATEST_PROTOCOL_VERSION
    return load("mcp.types.version:LATEST_HANDSHAKE_VERSION")


def without_limit(transport: Callable[..., Any]) -> dict[str, Any]:
    """The options with which ``transport`` takes answers of any size, such as pictures."""
    known = inspect.signature(transport).parameters
    return {"max_sse_event_size": None} if "max_sse_event_size" in known else {}


def signed_in(code: str, state: str, issuer: str | None) -> Any:
    """What the callback of a sign-in returns; 2.x also checks who answered."""
    if IS_FIRST:
        return code, state
    return _auth.AuthorizationCodeResult(code=code, state=state, iss=issuer)


def tool_server(
    name: str,
    instructions: str,
    list_tools: Callable[[Scope], Awaitable[list[Any]]],
    call_tool: Callable[[Scope, str, dict[str, Any]], Awaitable[Any]],
) -> Any:
    """A server of tools over HTTP; both functions get the ASGI scope of the request.

    Arguments that do not fit the schema of their tool, and errors, are the result of a
    call that failed.
    """
    if IS_FIRST:
        return _first_tool_server(name, instructions, list_tools, call_tool)
    schemas: dict[str, Any] = {}

    async def listed(ctx: Any, _params: Any) -> Any:
        tools = await list_tools(ctx.request.scope)
        schemas.clear()
        schemas.update({tool.name: tool.input_schema for tool in tools})
        return types.ListToolsResult(tools=tools)

    async def called(ctx: Any, params: Any) -> Any:
        arguments = params.arguments or {}
        try:
            if params.name not in schemas:
                await listed(ctx, None)
            if (schema := schemas.get(params.name)) is not None:
                _jsonschema.validate(arguments, schema)
            return await call_tool(ctx.request.scope, params.name, arguments)
        except _jsonschema.ValidationError as error:
            said = f"Input validation error: {error.message}"
        except Exception as error:  # noqa: BLE001 - the caller is told
            said = str(error)
        content = [types.TextContent(type="text", text=said)]
        return made(types.CallToolResult, content=content, isError=True)

    return _lowlevel.Server(
        name,
        version=VERSION,
        instructions=instructions,
        on_list_tools=listed,
        on_call_tool=called,
    )


def _first_tool_server(
    name: str, instructions: str, list_tools: Callable, call_tool: Callable
) -> Any:
    server = _lowlevel.Server(name, instructions=instructions)

    @server.list_tools()
    async def listed() -> Any:
        return await list_tools(server.request_context.request.scope)

    @server.call_tool()
    async def called(tool: str, arguments: dict[str, Any]) -> Any:
        scope = server.request_context.request.scope
        return await call_tool(scope, tool, arguments)

    return server


__all__ = [
    "IS_FIRST",
    "SMALL_SERVER",
    "VERSION",
    "code_of",
    "field",
    "http",
    "is_over",
    "made",
    "newest_handshake",
    "signed_in",
    "tool_server",
    "types",
    "without_limit",
]
