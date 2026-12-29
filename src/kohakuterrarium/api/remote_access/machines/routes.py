"""``/api/remote-access/machines``: the way in for machines of another network."""

from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth.dependencies import require_operator
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.rules import refused, remote_access
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.routing import Router

router = Router(dependencies=[Depends(require_operator)])


class OpenRequest(BaseModel):
    way: str


class CodeRequest(BaseModel):
    """``account``: whose machine it will be; without one that of who allows it."""

    account: int | None = None


@router.post("/open")
async def open_for_machines(
    body: OpenRequest, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Start opening one way for paired machines; the page of KT is not reachable there."""
    try:
        await remote.open(body.way, remote.machines)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/close")
async def close_for_machines(
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """Close it; the machines are away until it opens again, and stay paired."""
    await remote.close(remote.machines)
    return remote.status()


@router.post("/code")
async def new_code(
    body: CodeRequest, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Show a code for one more machine."""
    if remote.machines.state != "open":
        raise refused(WayError("not_open"))
    remote.machines.new_code(body.account)
    return remote.status()


@router.delete("/{machine_id}")
async def remove_machine(
    machine_id: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Take a machine away: its connection ends now, and its key is good for nothing.

    ``knows_code`` names it when its computer once joined with the pass code that is good
    now: it can come in with that until a new one is made for ``account``.
    """
    removed = await remote.machines.remove(machine_id)
    if removed is None:
        message = "this machine is not in the list"
        raise HTTPException(404, {"error": "device_unknown", "message": message})
    return {**remote.status(), **removed}


__all__ = ["router"]
