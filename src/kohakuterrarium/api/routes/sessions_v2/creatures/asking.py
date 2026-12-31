"""Whether one creature asks before it changes something."""

from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.sessions.creature.asking import (
    ask_as_before,
    asking_of,
    choose_asking,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class AskingBody(BaseModel):
    choice: Literal["ask", "free", "settings"]


class AskAgainBody(BaseModel):
    question: str


@router.get("/{session_id}/creatures/{creature_id}/asking")
async def read_asking(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """`asks` (null for a creature that cannot), and `whose` choice that is: made `here`,
    in `settings`, or when it was `start`ed; `settings` is what new creatures do. `ended`
    is the `question` that the user answered with "never ask again" and its `reach` (`all`
    or `mine`), while that holds; else null."""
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


@router.post("/{session_id}/creatures/{creature_id}/asking/as-before")
async def post_ask_as_before(
    session_id: str,
    creature_id: str,
    body: AskAgainBody,
    service: TerrariumService = Depends(get_service),
):
    """Take back the "never ask again" said on `question`, for every creature it was about."""
    found = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await ask_as_before(service, found, body.question)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
