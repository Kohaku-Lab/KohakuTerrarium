"""``/api/remote-access``: the switch, pairing and devices.

Whoever runs this KT may use them from anywhere. A new device is allowed by somebody KT
knows: at the computer, on a paired device, or signed in as an administrator. Somebody
with an account lets their own phones in, see :mod:`.own_phones`.
"""

from typing import Any

from fastapi import (
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
)
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.dependencies import (
    User,
    get_optional_user,
    require_operator,
)
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.page_mark import page_of
from kohakuterrarium.api.auth.gates.caller import is_at_the_computer
from kohakuterrarium.api.remote_access.agents.routes import router as agents_router
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.own_phones import router as own_phones_router
from kohakuterrarium.api.remote_access.rules import (
    CloseRequest,
    answers,
    may_answer,
    no_longer_waits,
    refused,
    remote_access,
)
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.routing import Router

router = Router()
router.include_router(agents_router, prefix="/agents")
router.include_router(own_phones_router, prefix="/mine")


class OpenRequest(BaseModel):
    way: str


class SetupRequest(BaseModel):
    """What the user typed for the open step."""

    name: str = Field(default="", max_length=300)
    key: str = Field(default="", max_length=1000, repr=False)
    # Where a program lies that KT does not find by itself.
    program: str = Field(default="", max_length=4096)


class MachineCodeRequest(BaseModel):
    """``account``: whose machine it will be; without one that of who allows it."""

    account: int | None = None


class AnswerRequest(BaseModel):
    allow: bool


class PageCodeRequest(BaseModel):
    """``page``: the other page's address, if known; ``here``: the asking page's own."""

    page: str = Field(default="", max_length=300)
    here: str = Field(default="", max_length=300)


class ElsewhereRequest(BaseModel):
    """The other open address the asking device goes to."""

    address: str = Field(max_length=300)


class PublicRequest(BaseModel):
    """``name`` is the address meant, which the desktop app needs."""

    allow: bool
    name: str = ""


_MANAGE = [Depends(require_operator)]


@router.get("", dependencies=_MANAGE)
async def get_status(remote: RemoteAccess = Depends(remote_access)) -> dict[str, Any]:
    """The switch, the code to scan, a device that waits, and the allowed devices."""
    return remote.status()


@router.post("/open", dependencies=_MANAGE)
async def open_way(
    body: OpenRequest, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Start opening one way; the status tells how it goes."""
    try:
        await remote.open(body.way)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/ways/{way_id}/download", dependencies=_MANAGE)
async def download_program(
    way_id: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Get the program a way needs; asked for only after the user agreed."""
    try:
        remote.download(way_id)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/ways/{way_id}/login", dependencies=_MANAGE)
async def log_in(
    way_id: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Open the login page of the company a fixed address belongs to."""
    try:
        remote.log_in(way_id)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/ways/{way_id}/setup", dependencies=_MANAGE)
async def set_up(
    way_id: str, body: SetupRequest, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Take what the user typed for a fixed address; a key is never returned."""
    try:
        remote.set_up(way_id, body.model_dump())
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.delete("/ways/{way_id}/setup", dependencies=_MANAGE)
async def forget_setup(
    way_id: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Forget a fixed address here; it stays in the user's account."""
    try:
        await remote.forget_setup(way_id)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/close", dependencies=_MANAGE)
async def close_way(
    body: CloseRequest | None = None, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Close a way, or every one without a way; the devices that use it are cut off."""
    await remote.close(way_id=body and body.way)
    return remote.status()


@router.post("/code", dependencies=_MANAGE)
async def new_code(remote: RemoteAccess = Depends(remote_access)) -> dict[str, Any]:
    """Show a code for one more device."""
    try:
        remote.new_code()
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/pages/code", dependencies=_MANAGE)
async def new_page_code(
    body: PageCodeRequest,
    request: Request,
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """Show a code that lets one page of another website in."""
    bound_host = getattr(request.app.state, "bound_host", "127.0.0.1")
    try:
        remote.pages.new_code(body.page, body.here, bound_host)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/requests/{request_id}", dependencies=[*_MANAGE, Depends(answers)])
async def answer_request(
    request_id: str,
    body: AnswerRequest,
    remote: RemoteAccess = Depends(remote_access),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Allow or refuse the device, page or machine that waits; a machine works for the
    account of who allows it, unless its code was made for another one."""
    if not remote.answer(request_id, body.allow, user.id if user else None):
        raise no_longer_waits()
    return remote.status()


@router.delete("/devices/{device_id}", dependencies=_MANAGE)
async def remove_device(
    device_id: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Forget a device and end what it has open."""
    if not await remote.remove_device(device_id):
        message = "this device is not in the list"
        raise HTTPException(404, {"error": "device_unknown", "message": message})
    return remote.status()


@router.post("/public", dependencies=_MANAGE)
async def set_public(
    body: PublicRequest, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Let requests from the internet in without a login of KT, or refuse them again."""
    try:
        await remote.set_public(body.allow, body.name)
    except WayError as exc:
        raise refused(exc) from exc
    except ValueError as exc:
        error = {"error": "config_toml_unsupported_shape", "message": str(exc)}
        raise HTTPException(400, error) from exc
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
    return True


@router.get("/self")
async def get_self(
    request: Request,
    can_manage: bool = Depends(_may_manage),
    known: bool = Depends(may_answer),
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """How the asking page reaches this server: at the computer, paired, or neither.

    A paired device also hears which other addresses are open.
    """
    device, page = device_of(request.scope), page_of(request.scope)
    paired = device or page
    return {
        "can_manage": can_manage,
        "can_answer": can_manage and known,
        "at_computer": is_at_the_computer(request),
        "device": {"id": paired.id, "name": paired.name} if paired else None,
        "page": page.origin if page else None,
        **({"elsewhere": remote.elsewhere(device.address)} if device else {}),
    }


@router.post("/self/elsewhere")
async def go_elsewhere(
    body: ElsewhereRequest,
    request: Request,
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, str]:
    """Let the paired device that asks use another open address too.

    ``link`` opens it there; ``ticket`` is what the link carries. Both are good once and
    for five minutes, at that address only.
    """
    device = device_of(request.scope)
    if device is None:
        raise _not_paired()
    try:
        ticket = remote.ticket_for(device.id, body.address)
    except WayError as exc:
        raise refused(exc) from exc
    return {"ticket": ticket, "link": f"{body.address}/#elsewhere={ticket}"}


def _not_paired() -> HTTPException:
    message = "this page does not come from a paired device"
    return HTTPException(409, {"error": "not_paired", "message": message})


@router.post("/self/leave")
async def leave(
    request: Request,
    after: BackgroundTasks,
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, bool]:
    """Forget the paired device or page that asks."""
    device = device_of(request.scope) or page_of(request.scope)
    if device is None:
        raise _not_paired()
    # Its connections end after this answer, which is one of them.
    after.add_task(remote.remove_device, device.id)
    return {"left": True}


# Machines of another network.


@router.post("/machines/open", dependencies=_MANAGE)
async def open_for_machines(
    body: OpenRequest, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Start opening one way for paired machines; the page of KT is not reachable there."""
    try:
        await remote.open(body.way, remote.machines)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/machines/close", dependencies=_MANAGE)
async def close_for_machines(
    body: CloseRequest | None = None, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Close one way, or every one without a way; the machines that came by it are away
    until it opens again, and stay paired."""
    await remote.close(remote.machines, body and body.way)
    return remote.status()


@router.post("/machines/code", dependencies=_MANAGE)
async def new_code_for_machine(
    body: MachineCodeRequest, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Show a code for one more machine."""
    if remote.machines.state != "open":
        raise refused(WayError("not_open"))
    remote.machines.new_code(body.account)
    return remote.status()


@router.delete("/machines/{machine_id}", dependencies=_MANAGE)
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
