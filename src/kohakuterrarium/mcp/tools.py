"""MCP meta-tools for discovery, tool calls, resources and connections.

These tools let agents interact with external MCP servers without
injecting MCP tools directly into the agent's tool list.
"""

import json
from dataclasses import replace
from typing import Any

from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.core.config.mcp_servers import load_global_mcp_servers
from kohakuterrarium.core.config.mcp_shapes import words_of
from kohakuterrarium.errors import KTError, MCPConfigError, MCPError, MCPToolError
from kohakuterrarium.llm.media.reference import file_reference_path
from kohakuterrarium.mcp.client import (
    MCPClientManager,
    MCPServerConfig,
    start_seconds,
)
from kohakuterrarium.mcp.connect.guard import touches_of
from kohakuterrarium.mcp.listing import (
    MAX_LINE_CHARS,
    clamp_line,
    first_nonempty_line,
    one_line,
    parse_page,
    search_tools,
    server_instructions,
    tool_names,
)
from kohakuterrarium.mcp.parameters import parameter_lines
from kohakuterrarium.mcp.refused import said_no
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger

misfit = deferred("kohakuterrarium.utils.install.trouble:misfit")
pydantic = deferred_module("pydantic")

logger = get_logger(__name__)

_DISCOVERY_HINT = (
    "Use mcp_list(server=<name>) for tools, mcp_list(query=<words>) to search, "
    "or mcp_list(server=<name>, tool=<tool>) to inspect one."
)


def _get_mcp_manager(context: Any) -> MCPClientManager:
    """Extract MCP manager from tool context."""
    if context and hasattr(context, "agent") and context.agent:
        mgr = getattr(context.agent, "_mcp_manager", None)
        if mgr:
            return mgr
    raise RuntimeError(
        "MCP is not available. No MCP manager found on the agent. "
        "Configure mcp_servers in creature config to enable MCP."
    )


def _server_touches(args: dict[str, Any], context: Any) -> list[tuple[str, Any]]:
    """What a call to the server that ``args`` name reaches: its program or address."""
    agent = getattr(context, "agent", None) if context else None
    servers = getattr(getattr(agent, "_mcp_manager", None), "servers", None) or {}
    info = servers.get(_str_arg(args.get("server")))
    return touches_of(info.config if info is not None else None)


def _says_read_only(args: dict[str, Any], context: Any) -> bool:
    """Whether the server says of the tool that ``args`` name that it changes nothing."""
    agent = getattr(context, "agent", None) if context else None
    servers = getattr(getattr(agent, "_mcp_manager", None), "servers", None) or {}
    info = servers.get(_str_arg(args.get("server")))
    name = _str_arg(args.get("tool"))
    offered = info.tools if info is not None else ()
    return any(one.get("read_only") is True for one in offered if one["name"] == name)


def _refresh_mcp_prompt(context: Any) -> None:
    """Refresh the agent's managed MCP prompt section after a state change."""
    agent = getattr(context, "agent", None) if context else None
    if agent is None:
        return
    refresh = getattr(agent, "_inject_mcp_tools_into_prompt", None)
    if not callable(refresh):
        return
    try:
        refresh()
    except Exception as e:
        logger.warning("Failed to refresh MCP prompt", error=str(e))


def _str_arg(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _find_server(servers: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((s for s in servers if s.get("name") == name), None)


def _page_status(total: int, offset: int, shown: int, label: str) -> str:
    if not shown:
        return f"Total: {total} {label}, showing 0."
    return f"Total: {total} {label}, showing {offset + 1}-{offset + shown}."


def _next_page_line(offset: int, shown: int, total: int, limit: int) -> str | None:
    if offset + shown >= total:
        return None
    return f"Next page: offset={offset + shown} limit={limit}"


def _server_header(
    server_name: str, meta: dict[str, Any] | None, tool_count: int
) -> str:
    if not meta:
        return clamp_line(f"MCP server: {server_name}")
    transport = meta.get("transport") or "unknown"
    status = meta.get("status", "connected")
    return clamp_line(
        f"MCP server: {server_name} ({transport}, {status}, {tool_count} tools)"
    )


def _resource_line(resource: dict[str, Any]) -> str:
    """Render one resource; its URI is never shortened."""
    line = f"  - {' '.join(resource['uri'].split())}"
    if resource["template"]:
        line += " (template)"
    detail = one_line(resource["description"] or resource["name"])
    return f"{line} — {detail}" if detail else line


def _not_ready(server: dict[str, Any]) -> str:
    """Why a server has no tools now."""
    if server.get("status") != "connecting":
        return "No tools available: server is not connected."
    said = "Still starting; its tools come as soon as it answers."
    wrote = str(server.get("wrote") or "").splitlines()
    return f"{said} It wrote last: {one_line(wrote[-1])}" if wrote else said


def _resource_error(action: str, exc: Exception, **fields: Any) -> ToolResult:
    """Return a refused request's message as is; log and label other failures."""
    if isinstance(exc, ValueError) and not isinstance(exc, pydantic.ValidationError):
        return ToolResult(error=str(exc))
    logger.error(f"MCP resource {action} failed", error=str(exc), **fields)
    return ToolResult(error=f"MCP resource {action} failed: {exc}")


@register_builtin("mcp_list")
class MCPListTool(BaseTool):
    """List MCP servers, their tools, and one tool's full parameters."""

    works = "here"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "mcp_list"

    @property
    def description(self) -> str:
        return (
            "List MCP servers and tools, search tools, or inspect one tool. Use it to "
            "discover what you can call. Not for calling one - use mcp_call."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "server": {
                    "type": "string",
                    "description": (
                        "Optional MCP server name. With tool: inspect that tool. "
                        "Otherwise list its tools or scope query."
                    ),
                },
                "tool": {
                    "type": "string",
                    "description": "Tool name to inspect; requires server.",
                },
                "query": {
                    "type": "string",
                    "description": (
                        "Words to look for in server names, tool names and "
                        "descriptions. The best matches come first."
                    ),
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Pagination offset (default 0).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 200,
                    "description": "Maximum items to return (default 50, max 200).",
                },
            },
        }

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        context = kwargs.get("context")
        try:
            mgr = _get_mcp_manager(context)
        except RuntimeError as e:
            return ToolResult(error=str(e))

        servers = mgr.list_servers()
        if not servers:
            return ToolResult(
                output="No MCP servers connected. Use mcp_connect to add one.",
                exit_code=0,
            )

        server_name = _str_arg(args.get("server"))
        tool_name = _str_arg(args.get("tool"))
        query = _str_arg(args.get("query"))
        offset, limit = parse_page(args)

        if tool_name:
            if not server_name:
                return ToolResult(
                    error=(
                        "Missing 'server' argument. Specify the server for this tool."
                    )
                )
            return self._tool_detail(mgr, servers, server_name, tool_name)
        if query:
            return self._search(servers, server_name, query, offset, limit)
        if server_name:
            return self._server_summary(mgr, servers, server_name, offset, limit)
        return self._overview(servers, offset, limit)

    def _overview(
        self, servers: list[dict[str, Any]], offset: int, limit: int
    ) -> ToolResult:
        total = len(servers)
        page = servers[offset : offset + limit]
        lines = ["Connected MCP servers:", ""]
        for srv in page:
            name = one_line(srv.get("name"))
            status = srv.get("status", "connected")
            transport = srv.get("transport") or "unknown"
            tool_count = len(srv.get("tools") or [])
            lines.append(f"  {name} ({transport}, {status}, {tool_count} tools)")
            if srv.get("error"):
                lines.append(f"    Error: {one_line(srv.get('error'))}")
            elif status == "connected":
                summary = first_nonempty_line(srv.get("instructions"), MAX_LINE_CHARS)
                if summary:
                    lines.append(f"    {summary}")
            elif status == "connecting":
                lines.append(f"    {_not_ready(srv)}")
            lines.append("")
        lines.append(_page_status(total, offset, len(page), "servers"))
        next_line = _next_page_line(offset, len(page), total, limit)
        if next_line:
            lines.append(next_line)
        lines.append(_DISCOVERY_HINT)
        return ToolResult(
            output="\n".join(clamp_line(line) for line in lines), exit_code=0
        )

    def _server_summary(
        self,
        mgr: MCPClientManager,
        servers: list[dict[str, Any]],
        server_name: str,
        offset: int,
        limit: int,
    ) -> ToolResult:
        try:
            tools = mgr.get_server_tools(server_name)
        except ValueError as e:
            return ToolResult(error=str(e))
        meta = _find_server(servers, server_name)
        status = (meta or {}).get("status", "connected")
        lines = [_server_header(server_name, meta, len(tools))]
        if status != "connected":
            error = (meta or {}).get("error")
            if error:
                lines.append(clamp_line(f"Error: {one_line(error)}"))
            lines.append(_not_ready(meta or {}))
            return ToolResult(output="\n".join(lines), exit_code=0)
        total = len(tools)
        page = tools[offset : offset + limit]
        lines.extend([_page_status(total, offset, len(page), "tools"), ""])
        if not total:
            lines.append("  (no tools reported)")
        for tool in page:
            name = one_line(tool.get("name"))
            desc = one_line(tool.get("description"))
            line = f"  - {name}"
            if desc:
                line += f" — {desc}"
            lines.append(line)
        next_line = _next_page_line(offset, len(page), total, limit)
        if next_line:
            lines.extend(["", next_line])
        return ToolResult(
            output="\n".join(clamp_line(line) for line in lines), exit_code=0
        )

    def _tool_detail(
        self,
        mgr: MCPClientManager,
        servers: list[dict[str, Any]],
        server_name: str,
        tool_name: str,
    ) -> ToolResult:
        try:
            tools = mgr.get_server_tools(server_name)
        except ValueError as e:
            return ToolResult(error=str(e))
        meta = _find_server(servers, server_name)
        status = (meta or {}).get("status", "connected")
        if status != "connected":
            error = (meta or {}).get("error")
            detail = f" ({status})" + (f": {error}" if error else "")
            return ToolResult(
                error=f"MCP server '{server_name}' is not connected{detail}"
            )
        tool = next((t for t in tools if t.get("name") == tool_name), None)
        if tool is None:
            return ToolResult(
                error=f"Tool '{tool_name}' not found on server '{server_name}'"
            )
        transport = (meta or {}).get("transport") or "unknown"
        tool_name_text = str(tool.get("name") or "")
        lines = [
            clamp_line(f"MCP server: {server_name} ({transport}, {status})"),
            f"Tool: {tool_name_text}",
        ]
        desc = str(tool.get("description") or "")
        if desc:
            lines[1] = f"Tool: {tool_name_text} — {desc}"
        lines.append("Parameters:")
        schema = tool.get("input_schema") or {}
        lines.extend(parameter_lines(schema) or ["  (none)"])
        lines.append("Server instructions:")
        instructions = server_instructions((meta or {}).get("instructions"))
        if instructions:
            lines.append(instructions)
        else:
            lines.append("(none)")
        return ToolResult(output="\n".join(lines), exit_code=0)

    def _search(
        self,
        servers: list[dict[str, Any]],
        server_name: str,
        query: str,
        offset: int,
        limit: int,
    ) -> ToolResult:
        if server_name and _find_server(servers, server_name) is None:
            return ToolResult(error=f"MCP server not found: {server_name}")
        hits = search_tools(servers, query, server=server_name or None)
        total = len(hits)
        scope = f" on server '{server_name}'" if server_name else ""
        display_query = one_line(query, 100)
        if not total:
            there = [srv for srv in servers if srv.get("tools")]
            there = [s for s in there if not server_name or s["name"] == server_name]
            lines = [clamp_line(f"No MCP tools matched '{display_query}'{scope}.")]
            lines += [
                f"  {one_line(s['name'])}: {tool_names(s['tools'])}" for s in there
            ]
            return ToolResult(output="\n".join(lines), exit_code=0)
        page = hits[offset : offset + limit]
        header = (
            f"MCP tools matching '{display_query}'{scope}: "
            f"{_page_status(total, offset, len(page), 'tools')}"
        )
        lines = [clamp_line(header), ""]
        for hit in page:
            name = one_line(hit.tool.get("name"))
            desc = one_line(hit.tool.get("description"))
            line = f"  - {hit.server} / {name}"
            if desc:
                line += f" — {desc}"
            lines.append(clamp_line(line))
        if not page:
            lines.append(f"  (offset {offset} is past the end)")
        next_line = _next_page_line(offset, len(page), total, limit)
        if next_line:
            lines.extend(["", next_line])
        return ToolResult(output="\n".join(lines), exit_code=0)


@register_builtin("mcp_call")
class MCPCallTool(BaseTool):
    """Call a tool on a connected MCP server."""

    works = "here"
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "mcp_call"

    @property
    def description(self) -> str:
        return (
            "Call one tool on a connected MCP server. Use it to run any tool a server "
            "exposes. Not for discovering what exists - use mcp_list."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "server": {
                    "type": "string",
                    "description": "MCP server name (see mcp_list)",
                },
                "tool": {
                    "type": "string",
                    "description": "Tool name on that MCP server",
                },
                "args": {
                    "type": "object",
                    "description": "Arguments to pass to the MCP tool",
                },
            },
            "required": ["server", "tool"],
        }

    def only_reads(self, args: dict[str, Any], context: Any = None) -> bool:
        return _says_read_only(args, context)

    def touches(
        self, args: dict[str, Any], context: Any = None
    ) -> list[tuple[str, Any]]:
        return _server_touches(args, context)

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        context = kwargs.get("context")
        try:
            mgr = _get_mcp_manager(context)
        except RuntimeError as e:
            return ToolResult(error=str(e))

        server = args.get("server", "")
        tool = args.get("tool", "")
        tool_args_raw = args.get("args", {})

        if not server:
            return ToolResult(
                error="Missing 'server' argument. Specify which MCP server to call."
            )
        if not tool:
            return ToolResult(
                error="Missing 'tool' argument. Specify which tool to call."
            )

        # Parse args if string
        if isinstance(tool_args_raw, str):
            try:
                tool_args = json.loads(tool_args_raw)
            except json.JSONDecodeError:
                return ToolResult(error=f"Invalid JSON in 'args': {tool_args_raw}")
        else:
            tool_args = tool_args_raw

        try:
            result = await mgr.call_tool(server, tool, tool_args)
            return ToolResult(output=result, exit_code=0)
        except (ValueError, MCPToolError) as e:
            return ToolResult(error=str(e))
        except Exception as e:
            logger.error("MCP call failed", server=server, tool=tool, error=str(e))
            told = said_no(server, e)
            return ToolResult(
                error=told if told != str(e) else f"MCP call failed: {told}"
            )


@register_builtin("mcp_list_resources")
class MCPListResourcesTool(BaseTool):
    """List the resources and resource templates of one MCP server."""

    works = "here"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "mcp_list_resources"

    @property
    def description(self) -> str:
        return (
            "List the readable resources of one MCP server. Use it to find the URI of "
            "live state or documents. Not for tools - use mcp_list."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "server": {
                    "type": "string",
                    "description": "MCP server name (see mcp_list).",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Pagination offset (default 0).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 200,
                    "description": "Maximum items to return (default 50, max 200).",
                },
            },
            "required": ["server"],
        }

    def touches(
        self, args: dict[str, Any], context: Any = None
    ) -> list[tuple[str, Any]]:
        return _server_touches(args, context)

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        try:
            mgr = _get_mcp_manager(kwargs.get("context"))
        except RuntimeError as e:
            return ToolResult(error=str(e))

        server = _str_arg(args.get("server"))
        if not server:
            return ToolResult(
                error="Missing 'server' argument. Specify which MCP server to list."
            )
        try:
            resources = await mgr.list_resources(server)
        except Exception as e:
            return _resource_error("list", e, server=server)

        offset, limit = parse_page(args)
        total = len(resources)
        page = resources[offset : offset + limit]
        lines = [
            clamp_line(f"Resources on MCP server: {server}"),
            _page_status(total, offset, len(page), "resources"),
        ]
        if page:
            lines.extend(["", *(_resource_line(resource) for resource in page)])
        next_line = _next_page_line(offset, len(page), total, limit)
        if next_line:
            lines.extend(["", next_line])
        return ToolResult(output="\n".join(lines), exit_code=0)


@register_builtin("mcp_read_resource")
class MCPReadResourceTool(BaseTool):
    """Read one resource from a connected MCP server."""

    works = "here"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "mcp_read_resource"

    @property
    def description(self) -> str:
        return (
            "Read one resource from a connected MCP server by URI. Use it to get live "
            "state or documents. Not for finding URIs - use mcp_list_resources."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "server": {
                    "type": "string",
                    "description": "MCP server name (see mcp_list).",
                },
                "uri": {
                    "type": "string",
                    "description": (
                        "Resource URI from mcp_list_resources, with any template "
                        "{placeholders} filled in."
                    ),
                },
            },
            "required": ["server", "uri"],
        }

    def touches(
        self, args: dict[str, Any], context: Any = None
    ) -> list[tuple[str, Any]]:
        path = file_reference_path(_str_arg(args.get("uri")))
        files = [("read", str(path))] if path is not None else []
        return [*_server_touches(args, context), *files]

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        try:
            mgr = _get_mcp_manager(kwargs.get("context"))
        except RuntimeError as e:
            return ToolResult(error=str(e))

        server = _str_arg(args.get("server"))
        uri = _str_arg(args.get("uri"))
        if not server:
            return ToolResult(
                error="Missing 'server' argument. Specify which MCP server to read."
            )
        if not uri:
            return ToolResult(
                error="Missing 'uri' argument. Specify which resource to read."
            )
        try:
            content = await mgr.read_resource(server, uri)
        except Exception as e:
            return _resource_error("read", e, server=server, uri=uri)
        return ToolResult(output=content, exit_code=0)


@register_builtin("mcp_connect")
class MCPConnectTool(BaseTool):
    """Connect to a new MCP server at runtime."""

    works = "off"
    # A stdio server is a program of its own.
    runs_code = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "mcp_connect"

    @property
    def description(self) -> str:
        return (
            "Connect to an MCP server by name or definition. Use it when a task needs "
            "a server's tools. Not for calling its tools - use mcp_call."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Name for this MCP server"},
                "transport": {
                    "type": "string",
                    "description": "stdio, streamable_http or sse; left out, it follows from command or url",
                },
                "command": {
                    "type": "string",
                    "description": "Executable command for stdio transport",
                },
                "args": {
                    "type": "array",
                    "description": "Command arguments for stdio transport",
                    "items": {"type": "string"},
                },
                "url": {
                    "type": "string",
                    "description": "URL for SSE or streamable_http transport",
                },
                "env": {
                    "type": "object",
                    "description": "Environment variables for stdio transport",
                    "additionalProperties": {"type": "string"},
                },
                "headers": {
                    "type": "object",
                    "description": "HTTP headers for SSE or streamable_http transport",
                    "additionalProperties": {"type": "string"},
                },
                "connect_timeout": {
                    "type": "number",
                    "description": "Optional timeout in seconds for the MCP connection",
                },
            },
            "required": ["name"],
        }

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        context = kwargs.get("context")
        try:
            mgr = _get_mcp_manager(context)
        except RuntimeError as e:
            return ToolResult(error=str(e))

        try:
            config = self._asked(args)
        except MCPError as e:
            return ToolResult(error=str(e))
        return await self._connect(mgr, config, context)

    def touches(
        self, args: dict[str, Any], context: Any = None
    ) -> list[tuple[str, Any]]:
        try:
            return touches_of(self._asked(args))
        except (KTError, ValueError):
            return []

    def _asked(self, args: dict[str, Any]) -> MCPServerConfig:
        """The server a call defines, or names from the registry.

        Raises :class:`MCPError` with what is wrong with the arguments.
        """
        name, transport = args.get("name", ""), args.get("transport", "")
        command, url = args.get("command", ""), args.get("url", "")
        cmd_args = args.get("args", [])
        timeout = args.get("connect_timeout", None)
        if not name:
            raise MCPConfigError("Missing 'name' argument. Give this server a name.")
        if not command and not url:
            return self._registered(name)
        if isinstance(cmd_args, str):
            cmd_args = words_of(cmd_args)
        try:
            seconds = float(timeout) if timeout not in (None, "") else None
        except (TypeError, ValueError):
            raise MCPConfigError(
                "'connect_timeout' must be a number if provided."
            ) from None
        return MCPServerConfig.from_entry(
            {
                "name": name,
                "transport": str(transport or "")
                or ("stdio" if command else "streamable_http"),
                "command": command,
                "args": cmd_args,
                "env": args.get("env", {}),
                "url": url,
                "headers": args.get("headers", {}),
                "connect_timeout": seconds,
            },
            expand_env=False,
        )

    @staticmethod
    def _registered(name: str) -> MCPServerConfig:
        """A server of the global registry."""
        entry = next(
            (s for s in load_global_mcp_servers() if s.get("name") == name), None
        )
        if entry is None:
            raise MCPConfigError(
                f"No registered MCP server named '{name}'. Provide either "
                "'command' (for stdio) or 'url' (for HTTP transports)."
            )
        return MCPServerConfig.from_entry(entry)

    async def _connect(
        self,
        mgr: MCPClientManager,
        config: MCPServerConfig,
        context: Any = None,
    ) -> ToolResult:
        name = config.name
        try:
            patience = config.connect_timeout or start_seconds(config)
            info = await mgr.connect(replace(config, connect_timeout=patience))
            _refresh_mcp_prompt(context)
            return ToolResult(
                output=f"Connected to {name}, {tool_names(info.tools)}", exit_code=0
            )
        except ImportError as e:
            return ToolResult(error=misfit("mcp") or f"MCP cannot be used here: {e}")
        except MCPError as e:
            return ToolResult(error=said_no(name, e))
        except Exception as e:
            return ToolResult(error=f"Failed to connect to {name}: {e}")


@register_builtin("mcp_disconnect")
class MCPDisconnectTool(BaseTool):
    """Disconnect from an MCP server."""

    works = "here"
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "mcp_disconnect"

    @property
    def description(self) -> str:
        return (
            "Disconnect a connected MCP server by name. Use it when you are done with "
            "a server's tools."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "server": {
                    "type": "string",
                    "description": "Name of the MCP server to disconnect",
                },
                "name": {
                    "type": "string",
                    "description": "Alias for server name",
                },
            },
        }

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        context = kwargs.get("context")
        try:
            mgr = _get_mcp_manager(context)
        except RuntimeError as e:
            return ToolResult(error=str(e))

        name = args.get("server", args.get("name", ""))
        if not name:
            return ToolResult(error="Missing 'server' or 'name' argument.")

        if await mgr.disconnect(name):
            _refresh_mcp_prompt(context)
            return ToolResult(output=f"Disconnected from {name}", exit_code=0)
        return ToolResult(error=f"Server not found: {name}")
