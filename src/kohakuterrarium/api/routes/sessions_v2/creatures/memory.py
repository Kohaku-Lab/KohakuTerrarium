"""Read and change the memory of a creature."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    read_creature,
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


class FormerFolder(BaseModel):
    """The folder a project had before, as ``kept.former`` names it."""

    folder: str


@router.get("/{session_id}/creatures/{creature_id}/memory")
async def read_memory(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """The notes; while its machine is away, those this server has of it.

    ``kept`` is then empty: only that machine has what later sessions read.
    """
    try:
        return await read_creature(
            service,
            session_id,
            creature_id,
            lambda cid: service.node_call(
                "memory.read", {"creature_id": cid}, creature=cid
            ),
            lambda copy: copy.memory(),
        )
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


@router.get("/{session_id}/creatures/{creature_id}/memory/earlier")
async def read_earlier(
    session_id: str,
    creature_id: str,
    name: str,
    where: str = "session",
    service: TerrariumService = Depends(get_service),
):
    """What a note said before it was changed or deleted, the newest text first."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    args = {"creature_id": cid, "name": name, "where": where}
    try:
        return await service.node_call("memory.earlier", args, creature=cid)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc


@router.post("/{session_id}/creatures/{creature_id}/memory/take-over")
async def take_memory_over(
    session_id: str,
    creature_id: str,
    req: FormerFolder,
    service: TerrariumService = Depends(get_service),
):
    """Go on with the kept notes of a project whose folder was renamed or moved."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    args = {"creature_id": cid, "folder": req.folder}
    try:
        return await service.node_call("memory.take_over", args, creature=cid)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except ValueError as e:
        raise HTTPException(400, str(e))
