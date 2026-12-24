"""Shell lines of the user in the working folder of a creature, on the creature's machine."""

from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.host_paths import require_unlimited
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()
_UNLIMITED = [Depends(require_unlimited)]


class ShellLine(BaseModel):
    """``id`` is the client's own: a line that comes again under it is not run again."""

    id: str = Field(min_length=8, max_length=64)
    line: str = Field(min_length=1)


async def _ask(
    service: TerrariumService, session_id: str, creature: str, name: str, **args: Any
) -> Any:
    cid = await resolve_creature_id(service, creature, session_id)
    try:
        return await service.node_call(name, {"creature_id": cid, **args}, creature=cid)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc


@router.post(
    "/{session_id}/creatures/{creature_id}/shell-lines", dependencies=_UNLIMITED
)
async def run_line(
    session_id: str,
    creature_id: str,
    req: ShellLine,
    service: TerrariumService = Depends(get_service),
):
    """Start a line; the ``machine`` and the ``folder`` it runs in."""
    return await _ask(
        service,
        session_id,
        creature_id,
        "attach.run_line",
        line_id=req.id,
        line=req.line,
    )


@router.get(
    "/{session_id}/creatures/{creature_id}/shell-lines/{line_id}",
    dependencies=_UNLIMITED,
)
async def read_line(
    session_id: str,
    creature_id: str,
    line_id: str,
    after: int = 0,
    service: TerrariumService = Depends(get_service),
):
    """What the line wrote from character ``after`` on; waits some seconds for news.

    ``running`` tells whether it goes on; at its end there is ``code``, ``stopped`` with
    the programs ``left`` open, or ``error``.
    """
    part = await _ask(
        service,
        session_id,
        creature_id,
        "attach.read_line",
        line_id=line_id,
        after=after,
    )
    if part is None:
        raise HTTPException(404, "the server does not know this command any more")
    return part


@router.delete(
    "/{session_id}/creatures/{creature_id}/shell-lines/{line_id}",
    dependencies=_UNLIMITED,
)
async def stop_line(
    session_id: str,
    creature_id: str,
    line_id: str,
    service: TerrariumService = Depends(get_service),
):
    """End the line and what it started."""
    known = await _ask(
        service, session_id, creature_id, "attach.stop_line", line_id=line_id
    )
    return {"known": known}
