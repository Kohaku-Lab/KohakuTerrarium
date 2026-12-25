"""Whether one creature asks before it changes something."""

from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.sessions.creature.asking import asking_of, choose_asking
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class AskingBody(BaseModel):
    choice: Literal["ask", "free", "settings"]


@router.get("/{session_id}/creatures/{creature_id}/asking")
async def read_asking(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """`asks` (null for a creature that cannot), and `whose` choice that is: made `here`,
    in `settings`, or when it was `start`ed; `settings` is what new creatures do."""
    found = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await asking_of(service, found)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc


@router.put("/{session_id}/creatures/{creature_id}/asking")
async def put_asking(
    session_id: str,
    creature_id: str,
    body: AskingBody,
    service: TerrariumService = Depends(get_service),
):
    """Have this creature `ask`, go ahead (`free`), or do as `settings` say."""
    found = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await choose_asking(service, found, body.choice)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
