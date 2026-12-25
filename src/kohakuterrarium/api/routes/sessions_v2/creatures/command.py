"""Per-creature slash command and inventory routes."""

import asyncio

from fastapi import Depends, HTTPException

from kohakuterrarium.api.routes.sessions_v2.creatures.chat import require_chat_workspace
from kohakuterrarium.api.deps import get_command_authority, get_service
from kohakuterrarium.api.routes.persistence.saved_parts import parts_or_404
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import SlashCommand
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.record import teams_saved
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    machine_of,
    resolve_creature_id,
)

fork_by_command = deferred(
    "kohakuterrarium.studio.sessions.cluster.fork_command:fork_by_command"
)
is_on_machines = deferred(
    "kohakuterrarium.studio.sessions.cluster.fork_command:is_on_machines"
)

router = Router()


@router.get("/{session_id}/creatures/{creature_id}/command-inventory")
async def get_creature_command_inventory(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict:
    """Return live commands and skills for one creature."""
    resolved = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await service.command_inventory(resolved)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Creature not found") from exc


@router.post("/{session_id}/creatures/{creature_id}/command")
@detachable
async def execute_creature_command(
    session_id: str,
    creature_id: str,
    body: SlashCommand,
    service: TerrariumService = Depends(get_service),
    authority: CommandAuthority = Depends(get_command_authority),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict:
    """Execute a user command against a creature.

    ``/fork`` copies the whole team, also where it is on several machines.
    """
    resolved = await resolve_creature_id(service, creature_id, session_id)
    rights = authority.on(await machine_of(service, resolved))
    try:
        tokens = body.command.strip().lstrip("/").lower().split(maxsplit=1)
        if tokens and tokens[0] in {"edit", "regen", "regenerate", "retry"}:
            await require_chat_workspace(service, resolved)
        if tokens and tokens[0] == "fork":
            await teams_saved(service)
            parts = await parts_or_404(session_id, service, folders)
            there = [part for part in parts if part.path is not None]
            if await asyncio.to_thread(is_on_machines, service, parts, body.args):
                return await fork_by_command(
                    service,
                    there,
                    resolved,
                    body.args,
                    find=folders.exact,
                    language=body.language,
                    typed=body.typed,
                )
        return await service.execute_command(
            resolved,
            body.command,
            body.args,
            principal=rights.principal,
            is_operator=rights.is_operator,
            folders=rights.open_here,
            language=body.language,
            typed=body.typed,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Creature not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
