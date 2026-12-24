"""What Settings does with the MCP servers of the machine it runs on."""

import asyncio
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, MCPError
from kohakuterrarium.mcp.client import (
    DEFAULT_MCP_CONNECT_TIMEOUT,
    MCPClientManager,
    MCPServerConfig,
    start_seconds,
)
from kohakuterrarium.studio.identity.mcp.servers import (
    find_server,
    load_servers,
    upsert_server,
)
from kohakuterrarium.utils.deferred import deferred

said_no = deferred("kohakuterrarium.mcp.refused:said_no")
Refusal = deferred("kohakuterrarium.utils.refusal:Refusal")
leaf_exceptions = deferred("kohakuterrarium.mcp.diagnose:leaf_exceptions")

# What a try may take beyond the time its connection has.
GRACE_SECONDS = 5.0


def listed() -> list[dict[str, Any]]:
    """Every server; ``probe_timeout`` is the longest its try can take, in seconds."""
    return [_row(server) for server in load_servers()]


def change(
    name: str, changes: dict[str, Any], based_on: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Overlay ``changes`` onto a saved server and return it.

    ``based_on`` is the row of the list the changes were made from: when the server is
    another one by now, ``ConflictError`` is raised and nothing is saved. One that is
    not there raises ``LookupError``, a wrong one ``ValueError``.
    """
    existing = _found(name)
    if based_on is not None and based_on != _row(existing):
        raise ConflictError(f"MCP server changed since it was read: {name}")
    return upsert_server({**existing, **changes, "name": name})


async def try_server(
    name: str, changes: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Connect, list the tools, and disconnect.

    ``changes`` are not saved; with them the server need not be saved either. A failure
    is returned as ``ok=False`` with its cause.
    """
    server = {**(_found(name) if not changes else find_server(name) or {})}
    server = {**server, **(changes or {}), "name": name}
    limit = _limit(server)
    begun = time.monotonic()
    try:
        names = await asyncio.wait_for(_tools_of(server), timeout=limit)
        result = {"ok": True, "tool_count": len(names), "tools": names}
    except MCPError as e:
        result = {"ok": False, "error": said_no(name, e)}
    except asyncio.TimeoutError:
        late = Refusal("away", f"{name} (MCP)").plain()
        result = {"ok": False, "error": f"{late}\nprobe timed out after {limit:g}s"}
    except Exception as e:
        result = {"ok": False, "error": _why(e)}
    return {**result, "elapsed_ms": int((time.monotonic() - begun) * 1000)}


def _found(name: str) -> dict[str, Any]:
    if (server := find_server(name)) is None:
        raise LookupError(f"MCP server not found: {name}")
    return server


def _row(server: dict[str, Any]) -> dict[str, Any]:
    return {**server, "probe_timeout": _limit(server)}


async def _tools_of(server: dict[str, Any]) -> list[str]:
    """The names of the tools a server offers; ``${VAR}`` is expanded for this only."""
    config = MCPServerConfig.from_entry(server)
    config.connect_timeout = _patience(server)
    manager = MCPClientManager()
    # In a creature this is its working folder; some servers do not start without one.
    manager.folder = Path.cwd
    try:
        return [one["name"] for one in (await manager.connect(config)).tools]
    finally:
        await manager.shutdown()


def _patience(server: dict[str, Any]) -> float:
    """The positive ``connect_timeout`` of the entry, or what its kind gets."""
    try:
        given = float(server.get("connect_timeout") or 0)
    except (TypeError, ValueError):
        given = 0.0
    if given > 0:
        return given
    try:
        return start_seconds(MCPServerConfig.from_entry(server, expand_env=False))
    except MCPError:
        return DEFAULT_MCP_CONNECT_TIMEOUT


def _limit(server: dict[str, Any]) -> float:
    return _patience(server) + GRACE_SECONDS


def _why(error: BaseException) -> str:
    """The root cause of a failure, typed MCP errors as they are."""
    root = leaf_exceptions(error)[0]
    if isinstance(root, MCPError):
        return str(root)
    return f"{type(root).__name__}: {root}" if str(root) else type(root).__name__


__all__ = ["change", "listed", "try_server"]
