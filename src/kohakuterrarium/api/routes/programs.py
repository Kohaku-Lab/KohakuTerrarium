"""Claude Code, Codex and Antigravity as creatures of a team, started by KT.

``node`` names a connected machine; without it the one of the server is meant.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException, Query

from kohakuterrarium.api.auth.dependencies import may_change_host
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.node.sessions.here import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred_module

as_creature = deferred_module("kohakuterrarium.studio.setup.as_creature")

router = Router()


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


__all__ = ["router"]
