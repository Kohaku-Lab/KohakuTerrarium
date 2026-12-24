"""Read and change the memory of a creature."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    place_to_read,
    resolve_creature_id,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class NoteWrite(BaseModel):
    """One note as the user leaves it; without ``text`` it is deleted.

    ``base`` is the ``change_id`` of the note the user edited, empty for a new
    one. Without it the note is replaced whatever it says. ``where`` is ``team``
    for a note the whole graph has, ``kept`` for one later sessions have too.
    """

    name: str
    text: str | None = None
    base: str | None = None
    where: str = "session"


@router.get("/{session_id}/creatures/{creature_id}/memory")
async def read_memory(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """The notes; while its machine is away, those this server has of it.

    ``kept`` is then empty: only that machine has what later sessions read.
    """
    cid, copy = await place_to_read(service, session_id, creature_id)
    if copy is not None:
        return await copy.memory()
    asked = {"creature_id": cid}
    try:
        return await service.node_call("memory.read", asked, creature=cid)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc


@router.put("/{session_id}/creatures/{creature_id}/memory")
async def write_memory(
    session_id: str,
    creature_id: str,
    req: NoteWrite,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    args = {"creature_id": cid, **req.model_dump()}
    try:
        return await service.node_call("memory.write", args, creature=cid)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except ValueError as e:
        raise HTTPException(400, str(e))
