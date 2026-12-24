"""Manage, probe, and inspect usage of registered MCP servers."""

import asyncio
import time
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import MCPError
from kohakuterrarium.mcp.client import (
    DEFAULT_MCP_CONNECT_TIMEOUT,
    MCPClientManager,
    MCPServerConfig,
)
from kohakuterrarium.studio.identity.mcp.record import MCPServerPatch, MCPServerRequest
from kohakuterrarium.studio.identity.mcp.servers import (
    delete_server,
    find_server,
    load_servers,
    upsert_server,
)
from kohakuterrarium.studio.identity.mcp.usage import find_creatures_using_server
from kohakuterrarium.utils.deferred import deferred

said_no = deferred("kohakuterrarium.mcp.refused:said_no")
Refusal = deferred("kohakuterrarium.utils.refusal:Refusal")
leaf_exceptions = deferred("kohakuterrarium.mcp.diagnose:leaf_exceptions")

router = Router()

_PROBE_GRACE_SECONDS = 5.0
# The fields of a server that never hold a key.
_WITHOUT_KEYS = ("name", "transport", "command", "connect_timeout", "probe_timeout")


class MCPServerEdit(MCPServerPatch):
    """A change of an MCP server.

    ``based_on`` is the row of the list it was made from: when the server is another
    one by now, nothing is saved.
    """

    based_on: dict[str, Any] | None = None


class MCPTestResult(BaseModel):
    """Report MCP connectivity, advertised tool count, and probe duration."""

    ok: bool
    error: str | None = None
    tool_count: int | None = None
    elapsed_ms: int | None = None


class CreatureRef(BaseModel):
    """Identify an installed creature or terrarium that references a server."""

    name: str
    kind: Literal["creature", "terrarium"]
    path: str


@router.get("/mcp")
async def list_mcp_servers(paths: HostPaths = Depends(get_host_paths)):
    """Return all registered MCP server configurations.

    ``probe_timeout`` on each row is the longest its test route can take, in seconds.
    An account that is no administrator's gets them without what signs in to them.
    """
    rows = [_row(server) for server in load_servers()]
    return {"servers": rows if paths.everything else [_without_keys(r) for r in rows]}


@router.post("/mcp", dependencies=[Depends(verify_admin_token)])
async def add_mcp_server(req: MCPServerRequest):
    """Validate and persist a complete MCP server registration."""
    try:
        upsert_server(req.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"status": "saved", "name": req.name}


@router.patch("/mcp/{name}", dependencies=[Depends(verify_admin_token)])
async def patch_mcp_server(name: str, body: MCPServerEdit):
    """Overlay explicitly supplied fields onto an existing MCP server.

    Unknown servers return 404, invalid merged configurations 400, and a server that
    changed since ``based_on`` was read 409.
    """
    existing = find_server(name)
    if existing is None:
        raise HTTPException(404, f"MCP server not found: {name}")
    if body.based_on is not None and body.based_on != _row(existing):
        raise HTTPException(409, f"MCP server changed since it was read: {name}")
    patch = body.model_dump(exclude_unset=True, exclude={"based_on"})
    merged = {**existing, **patch}
    # The path identity is authoritative even if model behavior changes later.
    merged["name"] = name
    try:
        upsert_server(merged)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"status": "saved", "name": name, "server": merged}


@router.delete("/mcp/{name}", dependencies=[Depends(verify_admin_token)])
async def remove_mcp_server(name: str):
    """Delete a registered MCP server by immutable name."""
    if not delete_server(name):
        raise HTTPException(404, f"MCP server not found: {name}")
    return {"status": "removed", "name": name}


@router.post(
    "/mcp/{name}/test",
    response_model=MCPTestResult,
    dependencies=[Depends(verify_admin_token)],
)
async def test_mcp_server(name: str) -> MCPTestResult:
    """Connect, list advertised tools, and disconnect.

    The connect uses the server's ``connect_timeout`` (20 seconds when
    unset). Failures are returned as ``ok=False`` with the root cause
    rather than as server errors.
    """
    server = find_server(name)
    if server is None:
        raise HTTPException(404, f"MCP server not found: {name}")
    limit = _probe_limit(server)
    start = time.monotonic()
    try:
        result = await asyncio.wait_for(_probe_server(server), timeout=limit)
    except MCPError as e:
        return MCPTestResult(
            ok=False,
            error=said_no(name, e),
            elapsed_ms=int((time.monotonic() - start) * 1000),
        )
    except asyncio.TimeoutError:
        late = Refusal("away", f"{name} (MCP)").plain()
        return MCPTestResult(
            ok=False,
            error=f"{late}\nprobe timed out after {limit:g}s",
            elapsed_ms=int((time.monotonic() - start) * 1000),
        )
    except Exception as e:
        return MCPTestResult(
            ok=False,
            error=_probe_error_text(e),
            elapsed_ms=int((time.monotonic() - start) * 1000),
        )
    elapsed = int((time.monotonic() - start) * 1000)
    return MCPTestResult(ok=True, tool_count=result["tool_count"], elapsed_ms=elapsed)


@router.get("/mcp/{name}/usage", response_model=list[CreatureRef])
async def mcp_server_usage(name: str) -> list[CreatureRef]:
    """List installed creatures and terrariums that reference this server.

    The catalog scan skips unreadable or missing configs because this endpoint
    reports references rather than catalog integrity.
    """
    refs = await asyncio.to_thread(find_creatures_using_server, name)
    return [CreatureRef(**r) for r in refs]


async def _probe_server(server: dict[str, Any]) -> dict[str, Any]:
    """Connect to a registry entry and return its advertised tool count.

    ``${VAR}`` markers are expanded for the connection only, and shutdown
    is attempted for every outcome.
    """
    cfg = MCPServerConfig.from_entry(server)
    cfg.connect_timeout = _probe_timeout(server)
    mgr = MCPClientManager()
    try:
        info = await mgr.connect(cfg)
        return {"tool_count": len(info.tools or [])}
    finally:
        try:
            await mgr.shutdown()
        except Exception:  # pragma: no cover - defensive
            pass


def _row(server: dict[str, Any]) -> dict[str, Any]:
    """A server as the list shows it."""
    return {**server, "probe_timeout": _probe_limit(server)}


def _without_keys(row: dict[str, Any]) -> dict[str, Any]:
    """A row without the fields that may hold a key; of the address the host stays."""
    try:
        address = urlsplit(str(row.get("url") or ""))
    except ValueError:
        address = urlsplit("")
    host = address.netloc.rpartition("@")[2]
    shown = {key: row[key] for key in _WITHOUT_KEYS if key in row}
    return {**shown, "url": f"{address.scheme}://{host}" if host else ""}


def _probe_timeout(server: dict[str, Any]) -> float:
    """Return the entry's positive ``connect_timeout`` or the default."""
    try:
        value = float(server.get("connect_timeout") or 0)
    except (TypeError, ValueError):
        value = 0.0
    return value if value > 0 else float(DEFAULT_MCP_CONNECT_TIMEOUT)


def _probe_limit(server: dict[str, Any]) -> float:
    """Return how long the test route waits on this entry before giving up."""
    return _probe_timeout(server) + _PROBE_GRACE_SECONDS


def _probe_error_text(error: BaseException) -> str:
    """Render a probe failure as its root cause, typed MCP errors verbatim."""
    if isinstance(error, MCPError):
        return str(error)
    root = leaf_exceptions(error)[0]
    if isinstance(root, MCPError):
        return str(root)
    return f"{type(root).__name__}: {root}" if str(root) else type(root).__name__
