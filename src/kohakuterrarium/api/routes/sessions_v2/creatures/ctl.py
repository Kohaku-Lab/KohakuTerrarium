"""Interrupt, start, or stop creatures and manage their background jobs.

Service routing reaches remote home workers and retries once when home-node routing
is stale.
"""

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import (
    ConflictError,
    HistoryMutationConflictError,
    error_text,
)
from kohakuterrarium.studio.sessions.creature import ctl as creature_ctl
from kohakuterrarium.studio.sessions.creature.cut_off import go_on_with
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class InterruptBody(BaseModel):
    """``send_now``: the turn makes way for the messages of the user that wait, or for
    the one of that ``event_id`` alone."""

    send_now: bool | str = False


@router.post("/{session_id}/creatures/{creature_id}/interrupt")
async def interrupt_creature(
    session_id: str,
    creature_id: str,
    body: InterruptBody | None = None,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        send_now = body.send_now if body is not None else False
        await creature_ctl.interrupt(service, session_id, cid, send_now=send_now)
        return {"status": "interrupted"}
    except HistoryMutationConflictError as exc:
        raise HTTPException(409, exc.detail()) from exc
    except ConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


class GoOnBody(BaseModel):
    """``more``: go on beyond the limit that ended the turn."""

    more: bool = False


@router.post("/{session_id}/creatures/{creature_id}/go-on")
async def go_on(
    session_id: str,
    creature_id: str,
    body: GoOnBody | None = None,
    service: TerrariumService = Depends(get_service),
):
    """Have a creature go on with a turn that a crash, a silent service or a limit cut off."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    asked = {"creature_id": cid, **({"more": True} if body and body.more else {})}
    try:
        going = await service.node_call("creatures.go_on", asked, creature=cid)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    return {"going": going}


class CutOffBody(BaseModel):
    """``id`` of what a restart cut off, as the list of open sessions gives it."""

    id: str


@router.post("/{session_id}/go-on")
async def go_on_after_restart(
    session_id: str,
    body: CutOffBody,
    service: TerrariumService = Depends(get_service),
):
    """Have every creature of a session go on that one restart of KT cut off."""
    try:
        going = await go_on_with(service, session_id, body.id)
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    return {"going": going}


class OutageBody(BaseModel):
    """``stop``: give up instead of asking the service again now."""

    stop: bool = False


@router.post("/{session_id}/creatures/{creature_id}/outage")
async def end_wait_for_service(
    session_id: str,
    creature_id: str,
    body: OutageBody | None = None,
    service: TerrariumService = Depends(get_service),
):
    """End the wait of a creature for the service of its model."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    stop = body is not None and body.stop
    try:
        waited = await service.node_call(
            "creatures.outage", {"creature_id": cid, "stop": stop}, creature=cid
        )
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    return {"waited": waited}


@router.post("/{session_id}/creatures/{creature_id}/start")
async def start_creature(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Start a creature; on a machine that is away only take back a stop that waits."""
    try:
        cid = await resolve_creature_id(service, creature_id, session_id)
    except HTTPException:
        cid = await resolve_creature_id(
            service, creature_id, session_id, or_absent=True
        )
        if not await creature_ctl.take_back_stop(service, cid):
            raise
        return {"status": "started", "creature_id": cid}
    try:
        await creature_ctl.start(service, session_id, cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    return {"status": "started", "creature_id": cid}


@router.post("/{session_id}/creatures/{creature_id}/stop")
async def stop_creature(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Stop a creature; ``waiting`` names it when its machine is away: it stops then."""
    cid = await resolve_creature_id(service, creature_id, session_id, or_absent=True)
    try:
        waiting = await creature_ctl.stop(service, session_id, cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    return {"status": "stopped", "creature_id": cid, "waiting": waiting}


@router.get("/{session_id}/creatures/{creature_id}/jobs")
async def list_creature_jobs(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await creature_ctl.list_jobs(service, session_id, cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.get("/{session_id}/creatures/{creature_id}/jobs/{job_id}/output")
async def creature_job_output(
    session_id: str,
    creature_id: str,
    job_id: str,
    after: int | None = None,
    service: TerrariumService = Depends(get_service),
):
    """What a job has written from byte ``after`` on (without it: its last lines)."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        output = await creature_ctl.job_output(service, session_id, cid, job_id, after)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    if output is None:
        raise HTTPException(404, f"job {job_id!r} not found")
    return output


@router.post("/{session_id}/creatures/{creature_id}/tasks/{job_id}/stop")
async def stop_creature_job(
    session_id: str,
    creature_id: str,
    job_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        ok = await creature_ctl.cancel_job(service, session_id, cid, job_id)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    if not ok:
        raise HTTPException(404, f"Task not found or already completed: {job_id}")
    return {"status": "cancelled", "job_id": job_id}


@router.post("/{session_id}/creatures/{creature_id}/promote/{job_id}")
async def promote_creature_job(
    session_id: str,
    creature_id: str,
    job_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        ok = await creature_ctl.promote_job(service, session_id, cid, job_id)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    return {"status": "promoted" if ok else "not_found"}
