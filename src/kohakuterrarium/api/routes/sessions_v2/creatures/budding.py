"""Let a creature become two, and take the second one back."""

from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.sessions.creature import budding
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class BudRequest(BaseModel):
    """How the second creature shall be; everything may be left out.

    It begins behind ``turn`` (in its version ``branch``), else with the whole
    conversation. ``folder`` is ``own`` for a copy of the Git project or ``same``;
    empty takes the copy where there can be one. ``task`` is said to the new creature,
    ``word`` to the one it comes from.
    """

    name: str = Field("", max_length=200)
    turn: int | None = None
    branch: int | None = None
    folder: Literal["", "own", "same"] = ""
    task: str = ""
    word: str = ""


@router.get("/{session_id}/creatures/{creature_id}/bud")
async def read_bud(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """What to know before a creature becomes two.

    ``cannot`` is empty or says why it cannot: ``outside``, ``program`` (another
    program runs it), ``unsaved`` or ``older`` (its machine). ``same_folder`` is empty
    or says why both have to work in one folder: ``not_a_repository``, ``no_git``,
    ``no_commit``, ``sandbox`` or ``limited``.
    """
    try:
        return await budding.bud_before(service, creature_id)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.post("/{session_id}/creatures/{creature_id}/bud")
async def make_bud(
    session_id: str,
    creature_id: str,
    req: BudRequest,
    service: TerrariumService = Depends(get_service),
):
    """Let a creature become two: the new one, its bud, has the same conversation,
    settings and notes, and goes its own way in the same team. A turn that runs goes on;
    the bud begins at its last finished step."""
    try:
        return await budding.bud(service, creature_id, **req.model_dump())
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.post("/{session_id}/creatures/{creature_id}/give-back")
async def give_bud_back(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Have a bud write down what the creature it comes from should know, and leave.

    That is a turn of the bud; afterwards the other one, which the answer names, has the
    text as a message. The record of the bud stays in the session.
    """
    try:
        return await budding.give_back(service, creature_id)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
