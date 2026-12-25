"""Per-creature slash command and inventory routes."""

from fastapi import Depends, HTTPException

from kohakuterrarium.api.routes.sessions_v2.creatures.chat import require_chat_workspace
from kohakuterrarium.api.deps import get_command_authority, get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import SlashCommand
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.service import TerrariumService

from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    machine_of,
    resolve_creature_id,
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
) -> dict:
    """Execute a user command against a creature."""
    resolved = await resolve_creature_id(service, creature_id, session_id)
    rights = authority.on(await machine_of(service, resolved))
    try:
        tokens = body.command.strip().lstrip("/").lower().split(maxsplit=1)
        if tokens and tokens[0] in {"edit", "regen", "regenerate", "retry"}:
            await require_chat_workspace(service, resolved)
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
