"""Manage, probe, and inspect usage of registered MCP servers.

Everything takes ``node`` for a connected machine, whose creatures use the servers of
that machine; without it this one is meant.
"""

import asyncio
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity.node_routing import (
    call_node_identity,
    is_host_target,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConflictError, MCPError
from kohakuterrarium.mcp.client import FIRST_START_SECONDS
from kohakuterrarium.mcp.entry.pasted import read_pasted
from kohakuterrarium.studio.identity.mcp.managed import change, listed, try_server
from kohakuterrarium.studio.identity.mcp.record import MCPServerPatch, MCPServerRequest
from kohakuterrarium.studio.identity.mcp.servers import delete_server, upsert_server
from kohakuterrarium.studio.identity.mcp.usage import find_creatures_using_server
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()

# How much longer the host waits than the try on the other machine may take.
_WAY_SECONDS = 15.0
# The fields of a server that never hold a key.
_WITHOUT_KEYS = ("name", "transport", "command", "connect_timeout", "probe_timeout")


class MCPServerEdit(MCPServerPatch):
    """A change of an MCP server.

    ``based_on`` is the row of the list it was made from: when the server is another
    one by now, nothing is saved.
    """

    based_on: dict[str, Any] | None = None


class MCPTestResult(BaseModel):
    """Report MCP connectivity, the advertised tools, and probe duration."""

    ok: bool
    error: str | None = None
    tool_count: int | None = None
    tools: list[str] = []
    elapsed_ms: int | None = None


class CreatureRef(BaseModel):
    """Identify an installed creature or terrarium that references a server."""

    name: str
    kind: Literal["creature", "terrarium"]
    path: str


class PastedText(BaseModel):
    """What the README of a server gives to paste."""

    text: str


@router.get("/mcp")
async def list_mcp_servers(
    node: str = "",
    paths: HostPaths = Depends(get_host_paths),
    service: TerrariumService = Depends(get_service),
):
    """Return all registered MCP server configurations.

    ``probe_timeout`` on each row is the longest its test route can take, in seconds.
    An account that is no administrator's gets them without what signs in to them.
    """
    if is_host_target(node):
        rows = listed()
    else:
        there = await call_node_identity(service, node, "list_mcp_servers")
        rows = there["servers"]
    return {"servers": rows if paths.everything else [_without_keys(r) for r in rows]}


@router.post("/mcp", dependencies=[Depends(verify_admin_token)])
async def add_mcp_server(
    req: MCPServerRequest,
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Validate and persist a complete MCP server registration."""
    server = req.model_dump()
    if not is_host_target(node):
        body = {"server": server}
        return await call_node_identity(service, node, "save_mcp_server", body)
    try:
        upsert_server(server)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"status": "saved", "name": req.name}


@router.post("/mcp/read", dependencies=[Depends(verify_admin_token)])
async def read_pasted_servers(body: PastedText) -> dict[str, Any]:
    """The servers that a pasted text describes; nothing is saved.

    The text is JSON for Claude, Cursor or VS Code, TOML of Codex, a command or an
    address. ``blanks`` are the places where it leaves something to fill in.
    """
    try:
        return read_pasted(body.text).to_dict()
    except MCPError as e:
        raise HTTPException(400, str(e)) from e


@router.patch("/mcp/{name}", dependencies=[Depends(verify_admin_token)])
async def patch_mcp_server(
    name: str,
    body: MCPServerEdit,
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Overlay explicitly supplied fields onto an existing MCP server.

    Unknown servers return 404, invalid merged configurations 400, and a server that
    changed since ``based_on`` was read 409.
    """
    given = {
        "name": name,
        "changes": body.model_dump(exclude_unset=True, exclude={"based_on"}),
        "based_on": body.based_on,
    }
    if not is_host_target(node):
        return await call_node_identity(service, node, "change_mcp_server", given)
    try:
        server = change(**given)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ConflictError as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"status": "saved", "name": name, "server": server}


@router.delete("/mcp/{name}", dependencies=[Depends(verify_admin_token)])
async def remove_mcp_server(
    name: str, node: str = "", service: TerrariumService = Depends(get_service)
):
    """Delete a registered MCP server by immutable name."""
    if not is_host_target(node):
        body = {"name": name}
        return await call_node_identity(service, node, "remove_mcp_server", body)
    if not delete_server(name):
        raise HTTPException(404, f"MCP server not found: {name}")
    return {"status": "removed", "name": name}


@router.post(
    "/mcp/{name}/test",
    response_model=MCPTestResult,
    dependencies=[Depends(verify_admin_token)],
)
async def test_mcp_server(
    name: str,
    body: MCPServerPatch | None = None,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> MCPTestResult:
    """Connect, list advertised tools, and disconnect.

    ``body`` holds changes of the server that are not saved. The connect uses the
    server's ``connect_timeout``; without one an address has 20 seconds and a program
    three minutes, because it may download itself first. Failures are returned as
    ``ok=False`` with the root cause rather than as server errors.
    """
    changes = body.model_dump(exclude_unset=True) if body is not None else {}
    if not is_host_target(node):
        patience = await _patience_there(service, node, name, changes)
        result = await call_node_identity(
            service,
            node,
            "test_mcp_server",
            {"name": name, "changes": changes},
            timeout=patience,
        )
        return MCPTestResult(**result)
    try:
        return MCPTestResult(**await try_server(name, changes))
    except LookupError as e:
        raise HTTPException(404, str(e)) from e


@router.get("/mcp/{name}/usage", response_model=list[CreatureRef])
async def mcp_server_usage(name: str) -> list[CreatureRef]:
    """List installed creatures and terrariums that reference this server.

    The catalog scan skips unreadable or missing configs because this endpoint
    reports references rather than catalog integrity.
    """
    refs = await asyncio.to_thread(find_creatures_using_server, name)
    return [CreatureRef(**r) for r in refs]


async def _patience_there(
    service: TerrariumService, node: str, name: str, changes: dict[str, Any]
) -> float:
    """How long to wait for a try on another machine."""
    there = await call_node_identity(service, node, "list_mcp_servers")
    saved = [s.get("probe_timeout") for s in there["servers"] if s.get("name") == name]
    known = [*saved, changes.get("connect_timeout"), FIRST_START_SECONDS]
    return max(float(one or 0) for one in known) + _WAY_SECONDS


def _without_keys(row: dict[str, Any]) -> dict[str, Any]:
    """A row without the fields that may hold a key; of the address the host stays."""
    try:
        address = urlsplit(str(row.get("url") or ""))
    except ValueError:
        address = urlsplit("")
    host = address.netloc.rpartition("@")[2]
    shown = {key: row[key] for key in _WITHOUT_KEYS if key in row}
    return {**shown, "url": f"{address.scheme}://{host}" if host else ""}
