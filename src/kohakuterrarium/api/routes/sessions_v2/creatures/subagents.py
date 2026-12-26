"""Read sub-agent conversations and message live sub-agent runs."""

from contextlib import suppress
from typing import Any

from fastapi import Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    read_creature,
    resolve_creature_id,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.unchanged import answer_if_new
from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.studio.persistence.artifacts.kept_copy import (
    KeptCopy,
    copy_of_connected,
)
from kohakuterrarium.studio.sessions.creature.subagents import (
    read_subagent_conversation_async as read_subagent_conversation,
    send_to_subagent,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class SubAgentMessage(BaseModel):
    content: str = ""
    message: str | None = None
    # Job identifiers disambiguate concurrent runs that share a name.
    job_id: str | None = None


@router.get("/{session_id}/creatures/{creature_id}/subagents/conversation")
async def read_subagent_conversation_route(
    session_id: str,
    creature_id: str,
    request: Request,
    job_id: str | None = Query(default=None),
    name: str | None = Query(default=None),
    run: int | None = Query(default=None),
    service: TerrariumService = Depends(get_service),
) -> Response:
    """Return a live or persisted sub-agent conversation.

    Job IDs select exact runs; names select saved runs. Completed user-side
    threads can receive follow-up messages. A run that its machine has no more, or
    one of a creature that cannot answer, is read from the session file here.
    """
    which = {"job_id": job_id, "name": name, "run": run}

    async def kept(copy: KeptCopy) -> dict[str, Any]:
        found = await copy.subagent(**which)
        return {**found, "session_id": session_id, "creature_id": copy.creature_id}

    try:
        found = await read_creature(
            service,
            session_id,
            creature_id,
            lambda cid: _where_it_runs(service, session_id, cid, which),
            kept,
        )
        return answer_if_new(found, request.headers)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc))
    except InvalidRequestError as exc:
        raise HTTPException(400, str(exc))
    except ConflictError as exc:
        raise HTTPException(409, str(exc))
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


async def _where_it_runs(
    service: TerrariumService, session_id: str, cid: str, which: dict[str, Any]
) -> dict[str, Any]:
    """What the creature's machine has of a run, else what this server's copy has."""
    found, missing = None, None
    try:
        found = await read_subagent_conversation(service, session_id, cid, **which)
    except NotFoundError as exc:
        missing = exc
    if found is not None and (found.get("live") or found["messages"]):
        return found
    if (copy := await copy_of_connected(service, cid)) is not None:
        with suppress(NotFoundError):
            found = await copy.subagent(**which)
    if found is None:
        raise missing
    return {**found, "session_id": session_id, "creature_id": cid}


@router.post("/{session_id}/creatures/{creature_id}/subagents/{name}/send")
async def send_subagent_route(
    session_id: str,
    creature_id: str,
    name: str,
    req: SubAgentMessage,
    service: TerrariumService = Depends(get_service),
):
    """Send a user message to a running sub-agent.

    A body ``job_id`` targets one exact run; the path name is the fallback.
    Completed task runs are read-only; user-side threads can be continued.
    """
    cid = await resolve_creature_id(service, creature_id, session_id)
    content = req.content if req.content else (req.message or "")
    if not content.strip():
        raise HTTPException(400, "message content is required")
    try:
        return await send_to_subagent(
            service, session_id, cid, name, content, job_id=req.job_id
        )
    except ConflictError as exc:
        raise HTTPException(409, str(exc))
    except InvalidRequestError as exc:
        raise HTTPException(400, str(exc))
    except NotFoundError as exc:
        raise HTTPException(404, str(exc))
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
