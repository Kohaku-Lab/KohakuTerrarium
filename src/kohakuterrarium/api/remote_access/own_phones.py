"""``/api/remote-access/mine``: the way in for the own phone of somebody with an account.

It needs no rights of an administrator and gives none: the phone gets to the login page,
and what the account may do there stays the same. Opening an address stays with whoever
runs this KT.
"""

from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_current_user
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.pairing.desk import shown
from kohakuterrarium.api.remote_access.pairing.qr import qr_path
from kohakuterrarium.api.remote_access.rules import (
    no_longer_waits,
    refused,
    remote_access,
)
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils.network.host_api import is_loopback

router = Router()


class AnswerRequest(BaseModel):
    allow: bool


class PageRequest(BaseModel):
    """``page``: the address of the page that asks, as its browser knows it."""

    page: str = Field(default="", max_length=300)


@lru_cache(maxsize=32)
def _picture(link: str) -> dict[str, Any]:
    return qr_path(link)


def _reachable(page: str) -> dict[str, Any] | None:
    """The address of the asking page as a code, unless only this computer has it."""
    parts = urlsplit(page)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    if is_loopback(parts.hostname):
        return None
    link = f"{parts.scheme}://{parts.netloc}"
    return {"link": link, "qr": _picture(link)}


def _status(remote: RemoteAccess, user: User, page: str) -> dict[str, Any]:
    """What the page of ``user`` shows (blocking)."""
    desk, origin = remote.desks.of(user.username), remote.open_at
    code = desk.code if origin else None
    link = f"{origin}/#pair={code}"
    request = desk.request
    waits = request is not None and request.answer == "waiting"
    connected = remote.connections.connected
    return {
        "address": origin,
        "here": None if origin else _reachable(page),
        "code": code
        and {
            "text": shown(code),
            "link": link,
            "qr": _picture(link),
            "seconds_left": desk.seconds_left(),
        },
        "code_voided": desk.voided,
        "request": (
            {
                "id": request.id,
                "number": request.number,
                "device": request.device,
                "seconds_left": desk.seconds_left(),
            }
            if waits
            else None
        ),
        "devices": [
            {
                "id": device.id,
                "name": device.name,
                "place": device.place,
                "added_at": device.added_at,
                "used_at": device.used_at,
                "connected": device.id in connected,
            }
            for device in remote.devices.all()
            if device.owner == user.username
        ],
    }


@router.get("")
async def my_way_in(
    page: str = "",
    user: User = Depends(get_current_user),
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """The open address, the caller's code and waiting phone, and their phones.

    While no address is open, ``here`` is the one the page came from, if a phone in the
    same network can use it.
    """
    return await run_in_io_executor(_status, remote, user, page[:300])


@router.post("/code")
async def my_new_code(
    body: PageRequest,
    user: User = Depends(get_current_user),
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """Show the caller a code for one phone of theirs; 409 while no address is open."""
    try:
        remote.new_code(remote.desks.of(user.username))
    except WayError as exc:
        raise refused(exc) from exc
    return await run_in_io_executor(_status, remote, user, body.page)


@router.post("/requests/{request_id}")
async def answer_my_phone(
    request_id: str,
    body: AnswerRequest,
    user: User = Depends(get_current_user),
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """Allow or refuse the phone that brought the caller's code."""
    if not remote.desks.of(user.username).answer(request_id, body.allow):
        raise no_longer_waits()
    return await run_in_io_executor(_status, remote, user, "")


@router.delete("/devices/{device_id}")
async def remove_my_phone(
    device_id: str,
    user: User = Depends(get_current_user),
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """Forget a phone of the caller and end what it has open."""
    devices = await run_in_io_executor(remote.devices.all)
    if not any(one.id == device_id and one.owner == user.username for one in devices):
        message = "this device is not in your list"
        raise HTTPException(404, {"error": "device_unknown", "message": message})
    await remote.remove_device(device_id)
    return await run_in_io_executor(_status, remote, user, "")


__all__ = ["router"]
