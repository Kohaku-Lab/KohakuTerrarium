"""The picture model of one creature, and how many of the last pictures go along."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.sessions.creature.pictures import (
    choose_pictures,
    pictures_of,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class PicturesBody(BaseModel):
    model: str | None = Field(None, max_length=256)
    last_pictures: int | None = Field(None, ge=-1, le=16)


@router.get("/{session_id}/creatures/{creature_id}/pictures")
async def read_pictures(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Whether the creature `has` the picture tool, which `model` draws and `whose`
    choice that is: made `here`, by the `creature`'s config, in `settings`, or by
    `nobody`; `last_pictures` go along with a request, -1 when the creature decides."""
    found = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await pictures_of(service, found)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc


@router.put("/{session_id}/creatures/{creature_id}/pictures")
async def put_pictures(
    session_id: str,
    creature_id: str,
    body: PicturesBody,
    service: TerrariumService = Depends(get_service),
):
    """Set what is given; null for `model` or `last_pictures` follows the settings."""
    found = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await choose_pictures(
            service, found, body.model_dump(exclude_unset=True)
        )
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
