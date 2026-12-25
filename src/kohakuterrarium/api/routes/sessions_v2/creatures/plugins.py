"""List and toggle plugins for a session-scoped creature."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.modules.plugin.base import PluginLockedError
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class TogglePluginRequest(BaseModel):
    """Select the plugin state, defaulting to enabled for compatibility."""

    enabled: bool = True


@router.get("/{session_id}/creatures/{creature_id}/plugins")
async def list_plugins(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await service.list_plugins(cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.post("/{session_id}/creatures/{creature_id}/plugins/{plugin_name}/toggle")
async def toggle_plugin(
    session_id: str,
    creature_id: str,
    plugin_name: str,
    req: TogglePluginRequest | None = None,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    enabled = req.enabled if req is not None else True
    try:
        return await service.toggle_plugin(cid, plugin_name, enabled)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except PluginLockedError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(404, str(e))
