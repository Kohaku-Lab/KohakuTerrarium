"""``/api/places``: where creatures work, as the page, the phone and the terminal show it.

``node`` names a connected machine whose creature works there; without it the server's
own way to the place is used.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.dependencies import is_operator
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.hypha.calling.desk import CODE_S, CallDesk
from kohakuterrarium.hypha.calling.script import line_for
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.lines.called import CALLERS
from kohakuterrarium.hypha.lines.docker import IMAGE
from kohakuterrarium.hypha.place import Place
from kohakuterrarium.hypha.saved import SavedPlaces, open_to_accounts
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.network.lan_address import lan_address

router = Router()


class PlaceBody(BaseModel):
    """A place to save; ``for_accounts`` opens it to accounts with limits."""

    text: str = Field(max_length=500)
    name: str = Field(max_length=200)
    for_accounts: bool = False
    made_here: bool = False


class PlaceText(BaseModel):
    """A place by its text or saved name."""

    text: str = Field(max_length=500)
    node: str = HOST_NODE
    path: str | None = None
    key: str = ""


class NewContainer(BaseModel):
    """An image to make a container of; empty for the one KT chooses."""

    image: str = Field(default="", max_length=300)
    node: str = HOST_NODE


class CallBody(BaseModel):
    """What the machine that calls will be named; empty for its own name."""

    name: str = Field(default="", max_length=40)


def _not_limited(paths: HostPaths = Depends(get_host_paths)) -> None:
    if paths.limited:
        raise HTTPException(403, "Your account may not change the places")


def _found(text: str, paths: HostPaths) -> Place:
    try:
        place = SavedPlaces().find(text)
    except PlaceTextError as error:
        raise HTTPException(400, str(error)) from error
    if paths.limited and not open_to_accounts(place):
        raise HTTPException(403, f"Your account may not work at {place.label}")
    return place


async def found_place(text: str, paths: HostPaths) -> Place:
    """The place ``text`` names for a caller; 400 for none, 403 for a closed one."""
    return await asyncio.to_thread(_found, text, paths)


async def chosen_place(text: str | None, paths: HostPaths) -> str | None:
    """The place of a start as a worker understands it too; None when none is named and
    empty for the computer the creature lives on."""
    return (await found_place(text, paths)).written if text else text


@router.get("")
async def list_places(
    paths: HostPaths = Depends(get_host_paths), operator: bool = Depends(is_operator)
) -> dict[str, Any]:
    """The saved places, the machines that call, and the image of a new container."""
    saved = [one.to_dict() for one in await asyncio.to_thread(SavedPlaces().all)]
    if paths.limited:
        saved = [one for one in saved if one["for_accounts"]]
    return {
        "places": saved,
        "callers": [] if paths.limited else CALLERS.names(),
        "image": IMAGE,
        "may_change": not paths.limited,
        "may_open": operator,
    }


@router.post("", dependencies=[Depends(_not_limited)])
async def save_place(
    body: PlaceBody, was: str = "", operator: bool = Depends(is_operator)
) -> dict[str, Any]:
    """Save a place under a name; ``was`` is the name of the entry to change."""
    facts = {"made_here": body.made_here, "for_accounts": body.for_accounts}
    if body.for_accounts and not operator:
        raise HTTPException(403, "Only an administrator opens a place to accounts")
    try:
        saved = await asyncio.to_thread(
            lambda: SavedPlaces().save(body.text, body.name, was=was, **facts)
        )
    except PlaceTextError as error:
        raise HTTPException(400, str(error)) from error
    return saved.to_dict()


@router.delete("/{name}", dependencies=[Depends(_not_limited)])
async def remove_place(
    name: str,
    clean: bool = False,
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Take a place off the list. ``clean`` first removes what KT put there; a container
    that KT made goes as a whole."""
    saved = {one.place.name: one for one in await asyncio.to_thread(SavedPlaces().all)}
    if clean and (one := saved.get(name)) is not None:
        asked = {"text": one.place.text, "container": one.made_here}
        await service.node_call("places.clean", asked, node=HOST_NODE)
    return (await asyncio.to_thread(SavedPlaces().remove, name)).to_dict()


async def _ask(service: TerrariumService, do: str, node: str, **given: Any) -> Any:
    try:
        return await service.node_call(f"places.{do}", given, node=node)
    except KeyError as error:
        raise HTTPException(404, f"Unknown machine: {node}") from error


@router.post("/check")
async def check_place(
    body: PlaceText,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> dict[str, Any]:
    """Whether a place answers: ``ok`` with ``about`` and ``ms``, or the ``reason``."""
    place = await found_place(body.text, paths)
    told = await _ask(service, "check", body.node, text=place.text)
    return {**told, "place": {"text": place.text, "label": place.label}}


@router.post("/know-host", dependencies=[Depends(_not_limited)])
async def know_host(
    body: PlaceText,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> dict[str, Any]:
    """Accept the key of a server, as :func:`check_place` told it."""
    place = await found_place(body.text, paths)
    return await _ask(service, "know_host", body.node, text=place.text, key=body.key)


@router.post("/browse")
async def browse_place(
    body: PlaceText,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> dict[str, Any]:
    """The folders at a place, for choosing one before a creature works there."""
    place = await found_place(body.text, paths)
    return await _ask(service, "browse", body.node, text=place.text, path=body.path)


@router.get("/containers", dependencies=[Depends(_not_limited)])
async def list_containers(
    node: str = HOST_NODE, service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """The containers there, or why there are none to show."""
    return await _ask(service, "containers", node)


@router.post("/containers", dependencies=[Depends(_not_limited)])
async def make_container(
    body: NewContainer, service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Make a container to work in; a job whose result has its ``text``."""
    asked = {"image": body.image}
    return await service.start_job("places.new_container", asked, node=body.node)


@router.get("/package-tools")
async def package_tools(
    config_path: str,
    node: str = HOST_NODE,
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """The tools of a creature that only the switch for packages lets go on."""
    found = await _ask(service, "package_tools", node, config_path=config_path)
    return {"tools": found}


def _addresses(request: Request) -> list[dict[str, str]]:
    """Where a machine can reach this server now: the address opened for other devices,
    and the port of this server when it listens on the network."""
    found = []
    if origin := request.app.state.remote_access.open_at:
        found.append({"kind": "opened", "address": origin})
    host, port = request.scope.get("server") or ("", None)
    if host and not host.startswith("127.") and host not in ("::1", "localhost"):
        host = lan_address() if host in ("0.0.0.0", "::") else host
        found.append({"kind": "network", "address": f"http://{host}:{port}"})
    return found


@router.post("/calls", dependencies=[Depends(_not_limited)])
async def new_call(body: CallBody, request: Request) -> dict[str, Any]:
    """The line to paste into a terminal of another computer, for each address; without
    an address ``lines`` is empty and the user opens one first."""
    desk: CallDesk = request.app.state.call_desk
    lines = []
    for one in await asyncio.to_thread(_addresses, request):
        code = desk.new_code(one["address"], body.name)
        lines.append(
            {
                **one,
                "code": code,
                "line": line_for(one["address"], code),
                "line_stay": line_for(one["address"], code, stay=True),
            }
        )
    return {"lines": lines, "seconds": int(CODE_S)}


@router.get("/calls/{code}", dependencies=[Depends(_not_limited)])
async def read_call(code: str, request: Request) -> dict[str, Any]:
    """Whether a machine used the code: ``waiting``, ``used`` with its ``name``, ``over``."""
    desk: CallDesk = request.app.state.call_desk
    return {"state": desk.state(code), "name": desk.name_of(code)}


@router.delete("/callers/{name}", dependencies=[Depends(_not_limited)])
async def let_go(name: str, request: Request) -> dict[str, Any]:
    """Let a machine that calls go; it does not come back by itself."""
    desk: CallDesk = request.app.state.call_desk
    desk.forget(name)
    if (line := CALLERS.line_of(name)) is not None:
        await line.let_go()
    return {"callers": [one for one in CALLERS.names() if one != name]}


__all__ = ["chosen_place", "found_place", "router"]
