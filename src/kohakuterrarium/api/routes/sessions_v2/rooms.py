"""What someone who follows a team asks of its rooms."""

from typing import Any

from fastapi import Depends, Query
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.managers.keeper import AccountManagers, managers_of
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.manage import calling
from kohakuterrarium.studio.sessions import rooms
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class ReadUpTo(BaseModel):
    """The last message the user has seen; without one, all are read."""

    message_id: str = ""


class ReadNow(BaseModel):
    """The ids of the creatures that read; without them, every member."""

    creatures: list[str] | None = None


@router.get("")
async def list_rooms(
    service: TerrariumService = Depends(get_service),
    managers: list[AccountManagers] = Depends(managers_of),
) -> dict[str, dict[str, dict[str, Any]]]:
    """Per running session and channel: its ``last`` message, how many are ``new`` to the
    user from ``first_new`` on, how many of those speak ``to_you``, and how many
    ``decisions`` it has. ``callable`` are the Gems and Symbionts that the user can name
    there from outside the team, and ``called`` is what became of that."""
    return await calling.rooms(service, managers)


@router.post("/{session_id}/{channel}/read")
async def read_room(
    session_id: str,
    channel: str,
    req: ReadUpTo,
    service: TerrariumService = Depends(get_service),
) -> dict[str, bool]:
    """The user has read a channel; ``changed`` when that was not known yet."""
    changed = await rooms.read_up_to(service, session_id, channel, req.message_id)
    return {"changed": changed}


@router.post("/{session_id}/{channel}/read-now")
async def read_now(
    session_id: str,
    channel: str,
    req: ReadNow,
    service: TerrariumService = Depends(get_service),
) -> dict[str, list[str]]:
    """Have creatures read now what waits for them in a channel; ``readers`` are the names
    of those who had something to read."""
    readers = await rooms.read_now(service, session_id, channel, req.creatures)
    return {"readers": readers}


@router.post("/{session_id}/{channel}/stop")
async def stop_team(
    session_id: str, channel: str, service: TerrariumService = Depends(get_service)
) -> dict[str, bool]:
    """Stop all members of a channel at once; ``stopped`` when somebody was at work."""
    return {"stopped": await rooms.stop_team(service, session_id, channel)}


@router.get("/{session_id}/{channel}/decisions")
async def list_decisions(
    session_id: str, channel: str, service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """The messages of a channel that settled something, newest first."""
    return {"messages": await rooms.decisions_in(service, session_id, channel)}


@router.put("/{session_id}/{channel}/decisions/{message_id}")
async def mark_decision(
    session_id: str,
    channel: str,
    message_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict[str, bool]:
    """Mark a message as one that settles something."""
    await rooms.decide(service, session_id, channel, message_id, True)
    return {"decided": True}


@router.delete("/{session_id}/{channel}/decisions/{message_id}")
async def unmark_decision(
    session_id: str,
    channel: str,
    message_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict[str, bool]:
    """Take the mark of a decision from a message."""
    await rooms.decide(service, session_id, channel, message_id, False)
    return {"decided": False}


@router.get("/{session_id}/{channel}/find")
async def find_messages(
    session_id: str,
    channel: str,
    q: str,
    limit: int = Query(rooms.FOUND_LIMIT, ge=1, le=200),
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """The newest messages of a channel with every word of ``q`` in them or their sender."""
    return await rooms.find_in(service, session_id, channel, q, limit)
