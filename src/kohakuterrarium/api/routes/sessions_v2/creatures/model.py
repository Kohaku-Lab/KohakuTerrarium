"""Switch the model used by a running creature, and the key that it uses first."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import ModelSwitch
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.sessions import lifecycle as _session_lifecycle
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

keys_of = deferred("kohakuterrarium.studio.sessions.creature.keys:keys_of")
choose_key = deferred("kohakuterrarium.studio.sessions.creature.keys:choose_key")

router = Router()


class KeyBody(BaseModel):
    key_id: str = Field("", max_length=64)


@router.post("/{session_id}/creatures/{creature_id}/model")
async def switch_creature_model(
    session_id: str,
    creature_id: str,
    req: ModelSwitch,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        model = await service.switch_model(cid, req.model)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except ValueError as e:
        raise HTTPException(400, str(e))
    # Cache the selection on the host so reads remain accurate if the worker
    # disconnects before the next metadata refresh.
    _session_lifecycle.update_remote_creature_model_meta(
        service, cid, model=model or "", llm_name=model or ""
    )
    return {"status": "switched", "model": model}


@router.get("/{session_id}/creatures/{creature_id}/keys")
async def read_keys(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """The `keys` of its model's `provider` by `id`, `name` and `state`, the `wanted` one,
    and `whose` choice that is: made `here`, by the `creature`'s config or by `nobody`.
    """
    found = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await keys_of(service, found)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc


@router.put("/{session_id}/creatures/{creature_id}/keys")
async def put_key(
    session_id: str,
    creature_id: str,
    body: KeyBody,
    service: TerrariumService = Depends(get_service),
):
    """Use `key_id` before the others; empty follows the order of the settings."""
    found = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await choose_key(service, found, body.key_id)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
