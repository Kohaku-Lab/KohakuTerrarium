"""Send to a creature whose machine may be away, and see what waits for it.

A page has no chat websocket while the machine is away, so what the user types goes
through these routes. A creature that can be reached gets it at once.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_command_authority, get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import ContentPartPayload
from kohakuterrarium.errors import error_text
from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.studio.attach.held_inputs import (
    ChatPlace,
    addressee,
    answers_alone,
    confirmed_as,
    held_answers,
    input_message,
    inputs_of_session,
    saved_addressee,
    take_answer_back,
    take_back,
    waiting_inputs,
)
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.away.absent import missed_creature
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import unheard_creature
from kohakuterrarium.terrarium.multi_node.service import (
    HOST_NODE,
    MultiNodeTerrariumService,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class TypedInput(BaseModel):
    """What a user typed; ``event_id`` is the page's own id for it, ``by`` which side
    of KT it is, ``answers`` the frames of answers to questions given before it."""

    content: str | list[ContentPartPayload]
    event_id: str
    branch_view: dict[str, int] | None = None
    by: str | None = None
    answers: list[dict[str, Any]] | None = None

    def to_frame(self, target: str) -> dict[str, Any]:
        """The frame a chat websocket would carry it in."""
        body = self.model_dump(exclude_none=True)
        return {"type": "input", "target": target, **body}


class GivenAnswers(BaseModel):
    """``answers`` are the frames in which a chat websocket would carry them."""

    answers: list[dict[str, Any]]


async def _find(
    service: TerrariumService, session_id: str, called: str
) -> tuple[str, str]:
    """The id of a creature and its machine, which may be away or miss its session."""
    info = await find_session_creature(service, session_id, called)
    several = isinstance(service, MultiNodeTerrariumService)
    if info is not None:
        home = service.home_of(info.creature_id) if several else None
        return info.creature_id, home or ""
    one = unheard_creature(service, called, session_id) if several else None
    if one is not None:
        return one.creature_id, one.node
    if several and (missed := missed_creature(service, called, session_id)):
        place, found_id = missed
        failed = record_of(service).returns.failed.get(place)
        if place[0] == HOST_NODE and failed is not None:
            # No machine keeps it for one whose file here cannot be read.
            raise HTTPException(409, failed.error)
        return found_id, place[0]
    # A server that was started again learns of a session when its machine is back.
    found = addressee(service, session_id, called)
    if found is None and several:
        found = await asyncio.to_thread(saved_addressee, service, session_id, called)
    if found is None:
        raise HTTPException(404, f"creature {called!r} not found")
    return found


@router.post("/{session_id}/creatures/{creature_id}/input")
async def send_input(
    session_id: str,
    creature_id: str,
    body: TypedInput,
    service: TerrariumService = Depends(get_service),
    authority: CommandAuthority = Depends(get_command_authority),
) -> dict:
    """Give a creature an input; ``waiting`` tells the entry when its machine is away."""
    found, node = await _find(service, session_id, creature_id)
    place = ChatPlace(session_id, found, creature_id)
    frame = confirmed_as(body.to_frame(creature_id), body.event_id)
    if _entry(service, found, body.event_id) is None:
        await _give(service, authority, place, node, frame)
    return {"waiting": _entry(service, found, body.event_id)}


async def _give(
    service: TerrariumService,
    authority: CommandAuthority,
    place: ChatPlace,
    node: str,
    frame: dict[str, Any],
) -> None:
    """Hand a creature an input, or keep it here while its machine ``node`` is away."""
    if node in ("", HOST_NODE):
        args = {**place.to_args(authority), "frame": frame}
        try:
            await service.node_call("attach.input", args, creature=place.creature_id)
        except KeyError as exc:
            raise HTTPException(404, error_text(exc)) from exc
        return
    message = input_message(authority, place, node, frame)
    if await service.messages.put(message) is Delivery.LOST:
        missing = isinstance(message.failure, KeyError)
        raise HTTPException(404 if missing else 409, str(message.failure))


def _entry(service: TerrariumService, creature_id: str, event_id: str) -> dict | None:
    waiting = waiting_inputs(service, creature_id)
    return next((one for one in waiting if one["event_id"] == event_id), None)


@router.post("/{session_id}/creatures/{creature_id}/input/answers")
async def send_answers(
    session_id: str,
    creature_id: str,
    body: GivenAnswers,
    service: TerrariumService = Depends(get_service),
    authority: CommandAuthority = Depends(get_command_authority),
) -> dict:
    """Answer questions of a creature; ``waiting`` has the answers its machine gets once it
    is back. One takes the place of another that waits for the same question."""
    found, node = await _find(service, session_id, creature_id)
    given = {one.get("event_id") for one in body.answers}
    for event_id in given:
        take_answer_back(service, found, event_id)
    place = ChatPlace(session_id, found, creature_id)
    frame = answers_alone(body.answers, creature_id)
    await _give(service, authority, place, node, frame)
    held = held_answers(service, found)
    return {"waiting": [one for one in held if one["event_id"] in given]}


@router.get("/{session_id}/creatures/{creature_id}/input")
async def list_waiting_input(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict:
    """The ``inputs`` that wait until the creature's machine is back, oldest first, and the
    ``answers`` to its questions."""
    found, _node = await _find(service, session_id, creature_id)
    return {
        "inputs": waiting_inputs(service, found),
        "answers": held_answers(service, found),
    }


@router.get("/{session_id}/input")
async def list_waiting_inputs(
    session_id: str, service: TerrariumService = Depends(get_service)
) -> dict:
    """As the list of one creature, for every creature of a session."""
    return {"inputs": inputs_of_session(service, session_id)}


@router.delete("/{session_id}/creatures/{creature_id}/input/{event_id}")
async def take_input_back(
    session_id: str,
    creature_id: str,
    event_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict:
    """Withdraw an input that waits; ``withdrawn`` is false when it is on its way."""
    found, _node = await _find(service, session_id, creature_id)
    return {"withdrawn": take_back(service, found, event_id)}


@router.delete("/{session_id}/creatures/{creature_id}/input/answers/{event_id}")
async def take_answer_of_input_back(
    session_id: str,
    creature_id: str,
    event_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict:
    """Take the answer to a question out of the inputs that wait."""
    found, _node = await _find(service, session_id, creature_id)
    take_answer_back(service, found, event_id)
    return {"withdrawn": True}
