"""``/api/remote-access``: the switch, pairing and devices, for this computer only."""

from typing import Any
from urllib.parse import urlsplit

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
)
from pydantic import BaseModel, Field
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.dependencies import (
    User,
    get_optional_user,
    require_operator,
)
from kohakuterrarium.api.auth.entrance_mark import device_of
from kohakuterrarium.api.auth.public_requests import host_name
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.routes._local import LOOPBACK, is_local

router = APIRouter()

_PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")


class OpenRequest(BaseModel):
    way: str


class SetupRequest(BaseModel):
    """What the user typed for the open step: ``name`` or ``key``."""

    name: str = Field(default="", max_length=300)
    key: str = Field(default="", max_length=1000, repr=False)


class AnswerRequest(BaseModel):
    allow: bool


def is_at_the_computer(conn: HTTPConnection) -> bool:
    """Whether the person asking sits at this computer, on one of its own pages.

    A page of any other site can also send requests to this computer from its browser,
    so the page's address counts as much as the caller's.
    """
    names = [conn.headers.get("host", "")]
    names += [urlsplit(origin).netloc for origin in conn.headers.getlist("origin")]
    return (
        is_local(conn)
        and all(host_name(name) in LOOPBACK for name in names)
        and not any(name in conn.headers for name in _PROXY_HEADERS)
    )


def at_the_computer(request: Request) -> None:
    """Dependency: refuse everybody who is not at this computer."""
    if not is_at_the_computer(request):
        message = "use from outside can only be managed at the computer"
        raise HTTPException(403, {"error": "only_at_computer", "message": message})


def _remote_access(request: Request) -> RemoteAccess:
    return request.app.state.remote_access


def _refused(exc: WayError) -> HTTPException:
    return HTTPException(409, {"error": exc.reason, "message": str(exc)})


_MANAGE = [Depends(require_operator), Depends(at_the_computer)]


@router.get("", dependencies=_MANAGE)
async def get_status(remote: RemoteAccess = Depends(_remote_access)) -> dict[str, Any]:
    """The switch, the code to scan, a device that waits, and the allowed devices."""
    return remote.status()


@router.post("/open", dependencies=_MANAGE)
async def open_way(
    body: OpenRequest, remote: RemoteAccess = Depends(_remote_access)
) -> dict[str, Any]:
    """Start opening one way; the status tells how it goes."""
    try:
        await remote.open(body.way)
    except WayError as exc:
        raise _refused(exc) from exc
    return remote.status()


@router.post("/ways/{way_id}/download", dependencies=_MANAGE)
async def download_program(
    way_id: str, remote: RemoteAccess = Depends(_remote_access)
) -> dict[str, Any]:
    """Get the program a way needs; asked for only after the user agreed."""
    try:
        remote.download(way_id)
    except WayError as exc:
        raise _refused(exc) from exc
    return remote.status()


@router.post("/ways/{way_id}/login", dependencies=_MANAGE)
async def log_in(
    way_id: str, remote: RemoteAccess = Depends(_remote_access)
) -> dict[str, Any]:
    """Open the login page of the company a fixed address belongs to."""
    try:
        remote.log_in(way_id)
    except WayError as exc:
        raise _refused(exc) from exc
    return remote.status()


@router.post("/ways/{way_id}/setup", dependencies=_MANAGE)
async def set_up(
    way_id: str, body: SetupRequest, remote: RemoteAccess = Depends(_remote_access)
) -> dict[str, Any]:
    """Take what the user typed for a fixed address; a key is never returned."""
    try:
        remote.set_up(way_id, body.model_dump())
    except WayError as exc:
        raise _refused(exc) from exc
    return remote.status()


@router.delete("/ways/{way_id}/setup", dependencies=_MANAGE)
async def forget_setup(
    way_id: str, remote: RemoteAccess = Depends(_remote_access)
) -> dict[str, Any]:
    """Forget a fixed address here; it stays in the user's account."""
    try:
        await remote.forget_setup(way_id)
    except WayError as exc:
        raise _refused(exc) from exc
    return remote.status()


@router.post("/close", dependencies=_MANAGE)
async def close_way(remote: RemoteAccess = Depends(_remote_access)) -> dict[str, Any]:
    """Close the tunnel and the entrance; every device is cut off."""
    await remote.close()
    return remote.status()


@router.post("/code", dependencies=_MANAGE)
async def new_code(remote: RemoteAccess = Depends(_remote_access)) -> dict[str, Any]:
    """Show a code for one more device."""
    try:
        remote.new_code()
    except WayError as exc:
        raise _refused(exc) from exc
    return remote.status()


@router.post("/requests/{request_id}", dependencies=_MANAGE)
async def answer_request(
    request_id: str, body: AnswerRequest, remote: RemoteAccess = Depends(_remote_access)
) -> dict[str, Any]:
    """Allow or refuse the device that waits."""
    if not remote.desk.answer(request_id, body.allow):
        message = "this device no longer waits"
        raise HTTPException(409, {"error": "request_over", "message": message})
    return remote.status()


@router.delete("/devices/{device_id}", dependencies=_MANAGE)
async def remove_device(
    device_id: str, remote: RemoteAccess = Depends(_remote_access)
) -> dict[str, Any]:
    """Forget a device and end what it has open."""
    if not await remote.remove_device(device_id):
        message = "this device is not in the list"
        raise HTTPException(404, {"error": "device_unknown", "message": message})
    return remote.status()


def _may_manage(
    request: Request,
    user: User | None = Depends(get_optional_user),
) -> bool:
    """Whether the asking page could use the switch without another login."""
    try:
        require_operator(request, user)
    except HTTPException:
        return False
    return is_at_the_computer(request)


@router.get("/self")
async def get_self(
    request: Request, can_manage: bool = Depends(_may_manage)
) -> dict[str, Any]:
    """How the asking page reaches this server: at the computer, paired, or neither."""
    device = device_of(request.scope)
    return {
        "can_manage": can_manage,
        "at_computer": is_at_the_computer(request),
        "device": {"id": device.id, "name": device.name} if device else None,
    }


@router.post("/self/leave")
async def leave(
    request: Request,
    after: BackgroundTasks,
    remote: RemoteAccess = Depends(_remote_access),
) -> dict[str, bool]:
    """Forget the paired device that asks."""
    device = device_of(request.scope)
    if device is None:
        message = "this page does not come from a paired device"
        raise HTTPException(409, {"error": "not_paired", "message": message})
    # Its connections end after this answer, which is one of them.
    after.add_task(remote.remove_device, device.id)
    return {"left": True}


__all__ = ["is_at_the_computer", "router"]
