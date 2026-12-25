"""Expose lab node discovery, status, and creature deployment routes.

The namespace returns 404 while no worker may connect and none is away. Node summaries tolerate unreachable workers so
operators can still see cluster membership and degraded status.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.dependencies import require_operator
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.machines.workers import has_workers
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.deploy import DeployError, deploy_creature_to_node
from kohakuterrarium.terrarium import MultiNodeTerrariumService
from kohakuterrarium.terrarium.service.node.unanswered import text_of
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


def nodes_service(
    request: HTTPConnection, service: TerrariumService = Depends(get_service)
) -> MultiNodeTerrariumService:
    """Dependency: the service of the caller; 404 while it has no workers."""
    if not has_workers(request.app.state, service):
        raise HTTPException(
            404,
            "no other machine may join this KohakuTerrarium, and none is away",
        )
    return service


@router.get("")
async def list_nodes(multi: MultiNodeTerrariumService = Depends(nodes_service)):
    """List this computer and the connected workers with best-effort creature counts."""
    return {"nodes": await node_rows(multi)}


async def node_rows(multi: MultiNodeTerrariumService) -> list[dict[str, Any]]:
    """This computer and the connected workers, with how many creatures each has.

    Nodes are asked concurrently, so the answer takes one request timeout at most.
    """
    nodes = [multi.node_id, *multi.connected_nodes()]
    return await asyncio.gather(*(_node_entry(multi, n) for n in nodes))


async def _node_entry(multi: Any, node_id: str) -> dict[str, Any]:
    """One node's list row; a failed service call marks it unreachable and says why."""
    entry: dict[str, Any] = {
        "node_id": node_id,
        "is_host": node_id == "_host",
        "status": "online",
    }
    # A node remains visible when its service call fails; status and a null
    # count distinguish transient unreachability from cluster removal.
    try:
        svc = multi.service_for(node_id)
        entry["creatures"] = len(await svc.list_creatures())
    except Exception as exc:
        entry["creatures"] = None
        entry["status"] = "unreachable"
        entry["error"] = error_text(exc) or type(exc).__name__
    return entry


@router.get("/{node_id}/status")
async def node_status(
    node_id: str, multi: MultiNodeTerrariumService = Depends(nodes_service)
):
    """Return one node's status, creature count, and optional Drive state."""
    if node_id not in (multi.node_id, *multi.connected_nodes()):
        raise HTTPException(404, f"unknown node: {node_id!r}")
    try:
        svc = multi.service_for(node_id)
        snapshot = await svc.status_snapshot()
        creatures = await svc.list_creatures()
    except Exception as e:
        raise HTTPException(503, f"node {node_id!r} unreachable: {text_of(e)}") from e
    # Drive status is optional because disabled or older workers may not expose
    # the runtime surface; node health should not fail for that omission.
    try:
        drive = (await svc.drive_runtime_status()).to_dict()
    except Exception:
        drive = None
    return {
        "node_id": node_id,
        "is_host": node_id == "_host",
        "ok": True,
        "creatures": len(creatures),
        "status_snapshot": snapshot,
        "drive": drive,
    }


class DeployCreatureRequest(BaseModel):
    """Identify the host-local creature workspace to copy to a worker."""

    workspace_path: str


@router.post("/{node_id}/deploy/creature", dependencies=[Depends(require_operator)])
async def deploy_creature(
    node_id: str,
    req: DeployCreatureRequest,
    multi: MultiNodeTerrariumService = Depends(nodes_service),
):
    """Copy a local creature workspace to a worker and return its remote path.

    The returned absolute path is suitable for a subsequent ``add_creature``
    request on that worker.
    """
    if node_id == "_host":
        raise HTTPException(
            400, "Cannot deploy to '_host' — host already has the workspace"
        )
    if node_id not in multi.connected_nodes():
        raise HTTPException(404, f"unknown node: {node_id!r}")
    try:
        target_path = await deploy_creature_to_node(
            multi.host, node_id, req.workspace_path
        )
    except DeployError as e:
        raise HTTPException(409, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    return {"target_path": target_path, "node_id": node_id}
