"""Claude Code, Codex and Antigravity as creatures of a team, started by KT.

``node`` names a connected machine; without it the one of the server is meant.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException, Query

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.dependencies import may_change_host
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.node.sessions.here import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred_module

as_creature = deferred_module("kohakuterrarium.studio.setup.as_creature")
installs = deferred_module("kohakuterrarium.studio.setup.installs")
kept = deferred_module("kohakuterrarium.studio.setup.kept")

router = Router()
_owner = [Depends(verify_admin_token)]


@router.get("")
async def list_programs(
    lang: str = Query(default="en"),
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> list[dict[str, Any]]:
    """The programs with their state: whether each is there and signed in."""
    if node in ("", HOST_NODE):
        return await asyncio.to_thread(as_creature.look, lang)
    try:
        return await service.node_call("programs.look", {"lang": lang}, node=node)
    except KeyError as error:
        raise HTTPException(404, f"Unknown machine: {node}") from error


@router.post("/{program}/prepare")
@detachable
async def prepare_program(
    program: str,
    lang: str = Query(default="en"),
    node: str = "",
    service: TerrariumService = Depends(get_service),
    may_install: bool = Depends(may_change_host),
) -> dict[str, Any]:
    """What a creature of ``program`` is started with: ``creature``, ``models``, ``model``.

    A missing package is installed first. What the user has to do comes as ``problem``.
    """
    if node in ("", HOST_NODE):
        return await as_creature.prepared_view(program, lang, may_install=may_install)
    try:
        return await service.node_call(
            "programs.prepare",
            {"program": program, "lang": lang, "may_install": may_install},
            node=node,
        )
    except KeyError as error:
        raise HTTPException(404, f"Unknown machine: {node}") from error


@router.get("/{program}/kept", dependencies=_owner)
async def read_kept(program: str) -> dict[str, Any]:
    """How far a program is that KT installs itself, in its app on a phone.

    ``kept``: ``version``, ``newer``, ``size``, ``stage`` (``asking``, ``fetching``,
    ``unpacking``, ``trying``, ``waiting`` until the maker answers, or empty), ``done``
    of ``total`` bytes, ``begun``, ``fault`` and ``expects`` (``download``, ``size``).
    ``signing_in``: whether it waits for a login in its terminal,
    ``/ws/programs/{program}/sign-in``.
    """
    await kept.look_for_newer(program)
    return kept.view(program)


@router.post("/{program}/kept", dependencies=_owner)
async def install_kept(program: str) -> dict[str, Any]:
    """Install the program, or its newest version, or go on with it."""
    if kept.view(program)["kept"]["version"]:
        kept.begin(program)
    else:
        await installs.begin(program)
    return kept.view(program)


@router.post("/{program}/kept/stop", dependencies=_owner)
async def stop_kept(program: str) -> dict[str, Any]:
    """Break off the installation; what has arrived stays."""
    await installs.stop(program)
    return kept.view(program)


@router.delete("/{program}/kept", dependencies=_owner)
async def remove_kept(program: str) -> dict[str, Any]:
    """Delete the program from the phone."""
    await installs.finish(program)
    await kept.remove(program)
    return kept.view(program)


@router.delete("/{program}/sign-in", dependencies=_owner)
async def end_sign_in(program: str) -> dict[str, Any]:
    """End the program that waits for a login."""
    await kept.end_sign_in(program)
    return kept.view(program)


__all__ = ["router"]
