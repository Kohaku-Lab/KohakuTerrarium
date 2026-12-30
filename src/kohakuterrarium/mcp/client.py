"""MCP client manager — manages connections to multiple MCP servers."""

import asyncio
import difflib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import MCPConfigError, MCPError, MCPToolError
from kohakuterrarium.mcp.connect.guard import ServerGuard, unguarded
from kohakuterrarium.mcp.connect.owner import Connection, kinds_of
from kohakuterrarium.mcp.connect.program import ProgramWords, names_a_folder
from kohakuterrarium.mcp.connect.ways import may_speak_another, open_way, ways_of
from kohakuterrarium.mcp.entry.server import MCPServerConfig
from kohakuterrarium.mcp.transports import normalize_mcp_transport
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.limits import current_limits
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.llm.message import ContentPart
    from kohakuterrarium.mcp.diagnose import HandshakeObserver

anyio = deferred_module("anyio")
pydantic = deferred_module("pydantic")
sdk = deferred_module("kohakuterrarium.mcp.sdk")
_observe = deferred("kohakuterrarium.mcp.diagnose:HandshakeObserver")
answer_of = deferred("kohakuterrarium.mcp.answers:answer_of")
contents_of = deferred("kohakuterrarium.mcp.answers:contents_of")
display_url = deferred("kohakuterrarium.mcp.diagnose:display_url")
explain_failure = deferred("kohakuterrarium.mcp.diagnose:explain_failure")
explain_timeout = deferred("kohakuterrarium.mcp.diagnose:explain_timeout")

logger = get_logger(__name__)

DEFAULT_MCP_CONNECT_TIMEOUT = 20.0
# A program may have to download itself before it answers for the first time.
FIRST_START_SECONDS = 180.0
# As many tools are named to somebody who asks for one that is not there.
_NAMED_TOOLS = 8
_METHOD_NOT_FOUND = -32601  # JSON-RPC error code
_CONNECTION_CLOSED = (-32000, "Connection closed")  # what the SDK answers itself


@dataclass
class MCPServerInfo:
    """Runtime info about a connected MCP server."""

    config: MCPServerConfig
    tools: list[dict[str, Any]] = field(default_factory=list)
    # "connecting", "connected", "restarting", "disconnected" or "error"
    status: str = "disconnected"
    error: str = ""
    instructions: str = ""  # Server instructions from the initialize result
    has_resources: bool = False  # Server declares the resources capability


def start_seconds(config: MCPServerConfig) -> float:
    """How long somebody who waits for a server without a time limit waits for it."""
    is_program = normalize_mcp_transport(config.transport) == "stdio"
    return FIRST_START_SECONDS if is_program else DEFAULT_MCP_CONNECT_TIMEOUT


def no_program_here(name: str) -> str:
    """Why a server is not started for an account that may not run programs."""
    return (
        f"MCP server {name} starts a program, "
        "which a limited account cannot do on this server"
    )


def _method_missing(exc: Exception) -> bool:
    """Whether ``exc`` is the server reporting an unsupported method."""
    return sdk.code_of(exc) == _METHOD_NOT_FOUND


def _never_sent(exc: Exception) -> bool:
    """Whether the server had ended before the request could reach it."""
    return isinstance(exc, (anyio.ClosedResourceError, anyio.BrokenResourceError))


def _cut_off(exc: Exception) -> bool:
    """Whether the server ended while it worked on the request."""
    message = getattr(getattr(exc, "error", None), "message", None)
    return (sdk.code_of(exc), message) == _CONNECTION_CLOSED


async def _list_pages(fetch: Callable[..., Awaitable[Any]], key: str) -> list[Any]:
    """Collect the ``key`` items from every page of an MCP listing."""
    items: list[Any] = []
    seen: set[str] = set()
    params = None
    while True:
        page = await fetch(params=params)
        items.extend(sdk.field(page, key))
        cursor = sdk.field(page, "nextCursor")
        if not cursor or cursor in seen:
            return items
        seen.add(cursor)
        params = sdk.types.PaginatedRequestParams(cursor=cursor)


def _is_read_only(tool: Any) -> bool:
    said = getattr(tool, "annotations", None)
    return sdk.field(said, "readOnlyHint") is True


def _tool_entry(tool: Any) -> dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description or "",
        "input_schema": sdk.field(tool, "inputSchema") or {},
        "read_only": _is_read_only(tool),
    }


def _resource_entry(item: Any, uri: Any, *, template: bool) -> dict[str, Any]:
    return {
        "uri": str(uri),
        "name": item.name,
        "description": item.description or "",
        "mime_type": sdk.field(item, "mimeType") or "",
        "template": template,
    }


async def _cancel_and_wait(task: asyncio.Task[Any]) -> None:
    """Cancel ``task`` and wait for it to settle without re-raising its outcome."""
    task.cancel()
    await asyncio.wait({task})
    if not task.cancelled():
        task.exception()


class ConnectReplaced(MCPError):
    """Another connect or disconnect of the server ended this attempt."""


class MCPClientManager:
    """Manages connections to multiple MCP servers.

    Each server gets its own ClientSession. Tools are discovered on connect
    and cached. The manager routes tool calls to the correct session.
    """

    def __init__(self) -> None:
        self._limited = current_limits() is not None
        self._servers: dict[str, MCPServerInfo] = {}
        self._sessions: dict[str, Any] = {}  # name -> ClientSession
        self._connections: dict[str, Connection] = {}  # name -> owner-task wrapper
        self._lock = asyncio.Lock()
        self._ended: set[str] = set()  # servers that ended by themselves
        # Why a server that the creature should have is not connected, by its name.
        self.missing: dict[str, str] = {}
        self._listing: set[asyncio.Task[None]] = set()
        self._used: set[str] = set()  # servers that were asked since they connected
        # The working folder of the creature, where programs start.
        self.folder: Callable[[], Path | None] = lambda: None
        # The rules of the creature for the programs and addresses of servers.
        self.guard: Callable[[], ServerGuard] = unguarded
        self._confined: set[str] = set()  # programs held to the working folder
        # Called when a connected server offers other tools than before.
        self.on_change: Callable[[], None] = lambda: None

    @property
    def servers(self) -> dict[str, MCPServerInfo]:
        return self._servers

    @property
    def used_programs(self) -> set[str]:
        """The servers that run here and may remember what a tool did."""
        return {
            name
            for name in self._used & self._servers.keys()
            if normalize_mcp_transport(self._servers[name].config.transport) == "stdio"
        }

    def may_connect(self, config: MCPServerConfig) -> bool:
        """Whether creatures here may use the server; under limits none is started."""
        return not self._limited or (
            normalize_mcp_transport(config.transport) != "stdio"
        )

    async def connect(self, config: MCPServerConfig) -> MCPServerInfo:
        """Connect to an MCP server and discover its tools.

        An HTTP error status or a refused connection during the handshake
        ends the attempt at once. Failures raise a typed
        :class:`~kohakuterrarium.errors.MCPError` naming the root cause
        (``MCPTimeoutError`` after ``connect_timeout``). Raises ImportError
        if the mcp package is not installed.
        """
        timeout = config.connect_timeout
        if timeout is not None and timeout <= 0:
            raise MCPConfigError("connect_timeout must be greater than 0")
        if not self.may_connect(config):
            raise MCPConfigError(no_program_here(config.name))
        if config.name in self._sessions:
            logger.warning("MCP server already connected", server=config.name)
            return self._servers[config.name]
        # An attempt of that name that is still open gives way to this one.
        await self._cleanup_connection(config.name, remove_server=False)

        refused: MCPError | None = None
        try:
            for way in ways_of(config.transport):
                try:
                    info = await self._attempt(config, way, timeout)
                except ConnectReplaced:
                    raise
                except MCPError as e:
                    refused = refused or e
                    if not may_speak_another(e):
                        break
                    timeout = timeout or DEFAULT_MCP_CONNECT_TIMEOUT
                else:
                    self._ended.discard(config.name)
                    return info
        except MCPConfigError as e:  # a transport nobody knows
            refused = e
        self._record_failure(config, refused)
        raise refused

    async def _attempt(
        self, config: MCPServerConfig, way: str, timeout: float | None
    ) -> MCPServerInfo:
        """Connect in one way; every failure is one typed error with its cause."""
        observer = _observe(way)
        words = ProgramWords(config.name) if way == "stdio" else None
        connect_task = asyncio.create_task(
            self._connect_impl(config, way, observer, words)
        )
        failed_task = asyncio.create_task(observer.failed.wait())
        try:
            done, _ = await asyncio.wait(
                {connect_task, failed_task},
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if connect_task not in done:
                await _cancel_and_wait(connect_task)
        except asyncio.CancelledError:
            await _cancel_and_wait(connect_task)
            self._broken_off(config)
            raise
        finally:
            failed_task.cancel()
            observer.disarm()
            if words is not None:
                words.close()

        if connect_task in done:
            if connect_task.cancelled():
                raise ConnectReplaced(
                    f"MCP server {config.name}: another connect or disconnect took "
                    "the place of this one"
                )
            if (cause := connect_task.exception()) is None:
                return connect_task.result()
            wrote = await words.last_of_all() if words else ""
            error = explain_failure(
                config, cause, observer, timeout=timeout, wrote=wrote
            )
        elif observer.failure is not None:
            cause = observer.failure.error or RuntimeError("handshake failed")
            error = explain_failure(config, cause, observer, timeout=timeout)
        else:
            cause = asyncio.TimeoutError()
            wrote = await words.last_of_all() if words else None
            error = explain_timeout(config, observer, float(timeout or 0), wrote=wrote)
        if error is cause:
            raise error
        raise error from cause

    def _broken_off(self, config: MCPServerConfig) -> None:
        """Note that nobody waits for this attempt any more."""
        info = self._servers.get(config.name)
        if info is not None and info.config is config:
            info.status = "error"
            info.error = f"MCP server {config.name}: connecting was broken off"

    def _record_failure(self, config: MCPServerConfig, error: BaseException) -> None:
        info = self._servers.get(config.name)
        if info is None:
            info = MCPServerInfo(config=config)
            self._servers[config.name] = info
        info.status = "error"
        info.error = str(error)
        logger.warning(
            "MCP connect failed",
            server=config.name,
            transport=config.transport,
            url=display_url(config.url),
            status=getattr(error, "status", None),
            error=str(error),
        )
        logger.debug(
            "MCP connect failure causes",
            server=config.name,
            cause=kinds_of(error.__cause__ or error),
        )

    async def _connect_impl(
        self,
        config: MCPServerConfig,
        way: str,
        observer: "HandshakeObserver",
        words: ProgramWords | None,
    ) -> MCPServerInfo:
        from mcp import ClientSession

        name = config.name
        info = MCPServerInfo(config=config, status="connecting")
        if name in self._ended and (before := self._servers.get(name)) is not None:
            # What it offers stays known while it starts again.
            info = replace(before, config=config, status="restarting", error="")
        self._servers[name] = info

        conn = Connection(words)
        # Registered before opening, so a cancelled or failed connect finds it.
        self._connections[name] = conn
        try:
            await conn.open(
                name,
                self._way_in(way, config, observer, words),
                ClientSession,
                message_handler=self._hearing(name),
                list_roots_callback=self._roots_for(config),
            )
            self._sessions[name] = conn.session
            info.instructions = conn.instructions
            info.has_resources = conn.has_resources
            info.tools = await self._read_tools(conn.session, info.has_resources)
            info.status = "connected"

            logger.info(
                "MCP server connected",
                server=name,
                transport=way,
                url=display_url(config.url),
                tools=len(info.tools),
            )
            return info
        except BaseException:
            # The server counts as connecting until the reason is known.
            if self._connections.get(name) is conn:
                await self._cleanup_connection(name, remove_server=False)
            else:
                await conn.aclose()
            raise

    def _way_in(
        self,
        way: str,
        config: MCPServerConfig,
        observer: "HandshakeObserver",
        words: ProgramWords | None,
    ) -> Any:
        """How the server is reached under the rules of the creature."""
        guard, folder = self.guard(), self.folder()
        self._confined.discard(config.name)
        if way == "stdio":
            held = guard.program(config, folder)
            if held is not config:
                self._confined.add(config.name)
            return open_way(way, held, observer, folder, words)
        guard.address(config.name, config.url)
        observer.check = partial(guard.address, config.name)
        return open_way(way, config, observer, folder, words)

    async def _read_tools(self, session: Any, has_resources: bool) -> list[dict]:
        """Every tool the server lists, on all pages of its list."""
        try:
            tools = await _list_pages(session.list_tools, "tools")
        except Exception as e:
            if not (has_resources and _method_missing(e)):
                raise
            tools = []
        return [_tool_entry(tool) for tool in tools]

    def _hearing(self, name: str) -> Callable[[Any], Awaitable[None]]:
        """What to do with a message that a server sends by itself."""
        told = False

        async def hear(message: Any) -> None:
            nonlocal told
            if isinstance(message, Exception):
                if not told:
                    logger.warning(
                        "MCP server prints lines that are no messages", server=name
                    )
                told = True
                return
            said = getattr(getattr(message, "root", message), "method", None)
            if said == "notifications/tools/list_changed":
                # Its answer comes on the stream that waits for this function.
                task = asyncio.create_task(self._list_again(name))
                self._listing.add(task)
                task.add_done_callback(self._listing.discard)

        return hear

    def _roots_for(self, config: MCPServerConfig) -> Callable[..., Any] | None:
        """Offers the working folder to a program that was given no folder itself."""
        if normalize_mcp_transport(config.transport) != "stdio":
            return None
        if names_a_folder(config) or self.folder() is None:
            return None

        async def roots(_context: Any) -> Any:
            folder = self.folder()
            if folder is None:
                return sdk.types.ListRootsResult(roots=[])
            root = sdk.types.Root(uri=folder.as_uri(), name=folder.name)
            return sdk.types.ListRootsResult(roots=[root])

        return roots

    async def folder_changed(self) -> None:
        """Tell the servers that work in the working folder that it is another one.

        A program that may write only in the former one starts again at its next call.
        """
        for name, conn in list(self._connections.items()):
            if name in self._confined and name in self._sessions:
                self._ended.add(name)
                await self._cleanup_connection(name, remove_server=False)
            elif conn.has_roots and conn.session is not None:
                try:
                    await conn.session.send_roots_list_changed()
                except Exception as e:
                    logger.debug("MCP server not told", server=name, error=str(e))

    async def _list_again(self, name: str) -> None:
        """Read the tools of a connected server again."""
        info, session = self._servers.get(name), self._sessions.get(name)
        if info is None or session is None:
            return
        try:
            tools = await self._read_tools(session, info.has_resources)
        except Exception as e:
            logger.warning("MCP tools not read again", server=name, error=str(e))
            return
        if tools != info.tools and self._sessions.get(name) is session:
            info.tools = tools
            self.on_change()

    async def _cleanup_connection(self, name: str, *, remove_server: bool) -> None:
        conn = self._connections.pop(name, None)
        if conn is not None:
            # aclose() drives the CM __aexit__ on the owner task — not
            # on whatever task called disconnect() — so anyio's
            # task-bound cancel scopes stay on a single task.
            await conn.aclose()

        self._sessions.pop(name, None)
        self._used.discard(name)

        if remove_server:
            info = self._servers.pop(name, None)
            if info is not None:
                info.status = "disconnected"

    async def disconnect(self, name: str) -> bool:
        """Disconnect from an MCP server."""
        if name not in self._servers:
            return False
        self._ended.discard(name)

        await self._cleanup_connection(name, remove_server=True)
        logger.info("MCP server disconnected", server=name)
        return True

    async def _ask(
        self, server_name: str, request: Callable[[Any], Awaitable[Any]]
    ) -> Any:
        """Send one request, to a new connection when the server ended before it.

        A request that the server took with it when it ended is not repeated.
        Raises ValueError when the server is not connected.
        """
        self._require(server_name)
        session = self._sessions.get(server_name)
        if session is None or sdk.is_over(session):
            session = await self._start_again(server_name, session)
        try:
            return await request(session)
        except Exception as e:
            if _cut_off(e):
                raise MCPError(await self._ended_during(server_name)) from e
            if not _never_sent(e):
                raise
        return await request(await self._start_again(server_name, session))

    async def _ended_during(self, name: str) -> str:
        said = (
            f"MCP server {name} ended during this call. It may have done a part of it; "
            "the next call starts the server again."
        )
        conn = self._connections.get(name)
        wrote = await conn.words.last_of_all() if conn and conn.words else ""
        return f"{said} It wrote last:\n{wrote}" if wrote else said

    async def _start_again(self, name: str, dead: Any) -> Any:
        """Connect a server that ended once more, unless another call did."""
        async with self._lock:
            session = self._sessions.get(name)
            if session is None or session is dead:
                if (info := self._servers.get(name)) is None:
                    raise ValueError(f"MCP server not connected: {name}")
                logger.info("MCP server ended, connecting again", server=name)
                self._ended.add(name)
                await self._cleanup_connection(name, remove_server=False)
                await self.connect(info.config)
            return self._sessions[name]

    async def call_tool_result(
        self, server_name: str, tool_name: str, args: dict[str, Any]
    ) -> Any:
        """Call a tool on a specific MCP server and return the raw ``CallToolResult``.

        Raises ValueError when the server is not connected or does not list
        the tool.
        """
        self._require(server_name)
        if not self._offers(server_name, tool_name):
            # A server may have got the tool without telling.
            await self._list_again(server_name)
            if not self._offers(server_name, tool_name):
                raise ValueError(self._no_such_tool(server_name, tool_name))

        self._used.add(server_name)
        return await self._ask(
            server_name, lambda session: session.call_tool(tool_name, arguments=args)
        )

    async def call_tool(
        self, server_name: str, tool_name: str, args: dict[str, Any]
    ) -> "str | list[ContentPart]":
        """Call a tool on a specific MCP server.

        Returns its text, or text and pictures as content parts. Other binary data is
        kept in a file, and the text says where. Raises :class:`MCPToolError` with the
        server's text when the tool itself failed.
        """
        result = await self.call_tool_result(server_name, tool_name, args)
        answer = await asyncio.to_thread(
            answer_of, result, f"{server_name}/{tool_name}"
        )
        if sdk.field(result, "isError"):
            raise MCPToolError(
                answer
                if isinstance(answer, str)
                else "\n".join(one.text for one in answer if one.type == "text")
            )
        return answer

    def _offers(self, server_name: str, tool_name: str) -> bool:
        info = self._servers.get(server_name)
        return info is None or any(one["name"] == tool_name for one in info.tools)

    def _no_such_tool(self, server_name: str, tool_name: str) -> str:
        names = [one["name"] for one in self._servers[server_name].tools]
        said = f"Tool '{tool_name}' not found on server '{server_name}'."
        if len(names) <= _NAMED_TOOLS:
            return f"{said} Available: {', '.join(names)}"
        near = difflib.get_close_matches(tool_name, names, n=_NAMED_TOOLS, cutoff=0.4)
        said += f" Near it: {', '.join(near)}." if near else ""
        return f"{said} mcp_list(server='{server_name}') lists its {len(names)} tools."

    def _require(self, server_name: str) -> None:
        """Raise ValueError unless the server runs or can be started again."""
        info = self._servers.get(server_name)
        if info is not None and info.status == "connecting":
            raise ValueError(f"MCP server is still connecting: {server_name}")
        if server_name not in self._sessions and server_name not in self._ended:
            raise ValueError(f"MCP server not connected: {server_name}")

    def _require_resources(self, server_name: str) -> None:
        self._require(server_name)
        if not self._servers[server_name].has_resources:
            raise ValueError(f"MCP server '{server_name}' does not provide resources")

    async def list_resources(self, server_name: str) -> list[dict[str, Any]]:
        """List a server's resources, then its templates, once per URI.

        Each entry has ``uri``, ``name``, ``description``, ``mime_type`` and
        ``template``; a template's ``uri`` contains ``{placeholders}``.
        Raises ValueError when the server is not connected or provides no
        resources.
        """
        self._require_resources(server_name)
        resources = await self._ask(
            server_name, lambda s: _list_pages(s.list_resources, "resources")
        )
        try:
            templates = await self._ask(
                server_name,
                lambda s: _list_pages(s.list_resource_templates, "resourceTemplates"),
            )
        except Exception as e:
            if not _method_missing(e):
                raise
            templates = []
        entries = [_resource_entry(r, r.uri, template=False) for r in resources]
        entries += [
            _resource_entry(t, sdk.field(t, "uriTemplate"), template=True)
            for t in templates
        ]
        return list({entry["uri"]: entry for entry in entries}.values())

    async def read_resource(
        self, server_name: str, uri: str
    ) -> "str | list[ContentPart]":
        """Read one resource on the server's open session, as text and pictures.

        Other binary contents are kept in a file, and the text says where.
        Raises ValueError when the server is not connected, provides no
        resources, or ``uri`` is not a valid URI.
        """
        self._require_resources(server_name)
        try:
            target = str(pydantic.AnyUrl(uri))
        except pydantic.ValidationError as e:
            raise ValueError(f"Invalid resource URI: {uri}") from e
        result = await self._ask(server_name, lambda s: s.read_resource(target))

        found = await asyncio.to_thread(contents_of, result.contents, uri)
        return found or "(empty resource)"

    def list_servers(self) -> list[dict[str, Any]]:
        """List all servers with their tools.

        ``wrote`` is what the program of a server that is still connecting wrote last.
        """
        result = []
        for name, info in self._servers.items():
            conn = self._connections.get(name)
            waits = info.status == "connecting" and conn is not None and conn.words
            result.append(
                {
                    "name": name,
                    "transport": info.config.transport,
                    "status": info.status,
                    "error": info.error,
                    "instructions": info.instructions,
                    "has_resources": info.has_resources,
                    "tools": info.tools,
                    "wrote": conn.words.last() if waits else "",
                }
            )
        return result

    def get_server_tools(self, server_name: str) -> list[dict[str, Any]]:
        """Get detailed tool info for a specific server."""
        info = self._servers.get(server_name)
        if not info:
            raise ValueError(f"MCP server not found: {server_name}")
        return info.tools

    async def shutdown(self) -> None:
        """Disconnect all servers."""
        for task in list(self._listing):
            task.cancel()
        names = list(self._servers.keys())
        for name in names:
            try:
                await self.disconnect(name)
            except Exception as e:
                logger.warning(
                    "Error disconnecting MCP server", server=name, error=str(e)
                )
