"""``/api/push``: which devices get notifications while no page of KT is open."""

from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.dependencies import refuse_anonymous
from kohakuterrarium.api.push.at_a_glance import at_a_glance
from kohakuterrarium.api.push.devices import PushDevice
from kohakuterrarium.api.push.in_app import SCHEME, is_here
from kohakuterrarium.api.push.notices import MOST_WORDS, WORDS, trying
from kohakuterrarium.api.push.proofs import proof_of
from kohakuterrarium.api.push.push import Push
from kohakuterrarium.api.remote_access.pairing.agent import device_name
from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils.deferred import deferred

check_device = deferred("kohakuterrarium.api.push.crypt:check_device")

router = Router()


_WANTS = ("waiting", "ended", "told", "given", "works", "preview", "answers")


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class DeviceBody(BaseModel):
    """A subscription as the browser gives it, the public ``key`` of KT it is for, the texts
    of notifications in the language of the page and which ones the user wants. ``was``:
    the id of this browser with the subscription it had before. ``answers``: it shows
    options and sends an answer by itself; ``works``: it wants to know that a turn runs.
    The app that KT runs in is addressed by ``app:`` and has no keys."""

    endpoint: str = Field(max_length=2000, pattern=rf"^(https://[^\s/]+/|{SCHEME})")
    keys: SubscriptionKeys
    key: str = Field(max_length=200)
    words: dict[str, str] = Field(default_factory=dict)
    waiting: bool = True
    ended: bool = True
    told: bool = True
    given: bool = True
    works: bool = False
    preview: bool = False
    answers: bool = False
    was: str = Field(default="", max_length=64)


class Mine:
    """The devices of the caller's account."""

    def __init__(
        self, request: Request, user: User | None = Depends(get_optional_user)
    ) -> None:
        refuse_anonymous(request, user)
        self.request = request
        self.user = user
        self.id = None if user is None else user.id
        self.push: Push = request.app.state.push

    def device(self, id: str) -> PushDevice:
        """One of them; blocks."""
        device = self.push.devices.get(id)
        if device is None or device.user != self.id:
            raise HTTPException(404, "This device gets no notifications")
        return device

    def put(self, body: DeviceBody) -> PushDevice:
        """Switch the device of the request on; blocks."""
        if body.endpoint.startswith(SCHEME):
            if not is_here():
                raise HTTPException(422, "This KT runs in no app")
        else:
            try:
                check_device(body.keys.p256dh, body.keys.auth)
            except ValueError as exc:
                raise HTTPException(422, "These are not the keys of a browser") from exc
        if body.key != self.push.keys.public():
            raise HTTPException(409, "The browser has a subscription for another key")
        words = {word: body.words.get(word, "")[:MOST_WORDS] for word in WORDS}
        wants = {name: getattr(body, name) for name in _WANTS}
        device = self.push.devices.put(
            was=body.was,
            name=device_name(self.request.headers.get("user-agent", "")),
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            key=body.key,
            user=self.id,
            proof=proof_of(self.request, self.user),
            server=run_state.SERVER_KEY or "",
            words=words,
            wants=wants,
        )
        if device is None:
            raise HTTPException(410, "This device was switched off")
        return device


def _row(device: PushDevice) -> dict[str, Any]:
    names = ("id", "name", "since", "trouble")
    return {name: getattr(device, name) for name in names}


@router.get("")
async def push_devices(mine: Mine = Depends()) -> dict[str, Any]:
    """The key a browser subscribes with, the devices that get notifications and the ids of
    those that were switched off."""
    key = await run_in_io_executor(mine.push.keys.public)
    devices = await mine.push.devices_of(mine.id)
    off = await run_in_io_executor(mine.push.devices.off, mine.id)
    return {"key": key, "devices": [_row(device) for device in devices], "off": off}


@router.get("/now")
async def told_now(mine: Mine = Depends()) -> dict[str, Any]:
    """What waits, what goes on and what the Gems found, in short, see
    :func:`~kohakuterrarium.api.push.at_a_glance.at_a_glance`."""
    return await at_a_glance(mine.push, mine.id)


@router.put("/devices")
async def switch_on(body: DeviceBody, mine: Mine = Depends()) -> dict[str, Any]:
    """Send notifications to the browser that asks, also while no page is open."""
    device = await run_in_io_executor(mine.put, body)
    mine.push.follow(mine.id)
    return _row(device)


@router.delete("/devices/{device_id}")
async def switch_off(device_id: str, mine: Mine = Depends()) -> dict[str, Any]:
    """Send a device of the caller nothing any more."""
    device = await run_in_io_executor(mine.device, device_id)
    await run_in_io_executor(mine.push.devices.switch_off, device.id)
    return {"id": device.id}


@router.post("/devices/{device_id}/try")
async def try_it(device_id: str, mine: Mine = Depends()) -> dict[str, Any]:
    """Send a device a notification now; ``trouble`` says why that did not work."""
    device = await run_in_io_executor(mine.device, device_id)
    sent = await mine.push.send(device, trying(device))
    return {"sent": sent.ok, "trouble": sent.trouble}


__all__ = ["router"]
