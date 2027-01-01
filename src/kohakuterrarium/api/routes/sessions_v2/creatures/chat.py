"""Expose per-creature chat, editing, history, and branch operations.

Service routing sends remote creature operations to their home workers.
"""

import asyncio
from contextlib import suppress
from typing import Any

from fastapi import Depends, Header, HTTPException, Request

from kohakuterrarium.api.answers.json_response import json_response
from kohakuterrarium.api.caller.asked_call import asked_call
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    read_creature,
    resolve_creature_id,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import (
    AgentChat,
    BranchMutationResponse,
    MessageEdit,
    RegenerateRequest,
)
from kohakuterrarium.errors import (
    ConflictError,
    HistoryMutationConflictError,
    NotFoundError,
    WorkspaceMoveError,
    error_text,
)
from kohakuterrarium.session.history.paging import (
    HistoryPagingError,
    require_bounded_history_page,
)
from kohakuterrarium.session.history.raw import UserMessageSelector
from kohakuterrarium.studio.persistence.live import files_node
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = Router()


async def require_chat_workspace(service, creature_id: str) -> None:
    """Raise while the creature takes no input because its workspace moves.

    Only sessions saved on this machine move.
    """
    if files_node(service) is None:
        return
    with suppress(KeyError):
        await service.node_call(
            "creatures.require_input",
            {"creature_id": creature_id},
            creature=creature_id,
        )


_DISCONNECT_POLL_S = 0.5


async def run_mutation_or_disconnect(
    request: Request,
    operation: Any,
    *,
    operation_name: str,
    session_id: str,
    creature_id: str,
):
    """Await a clear-way mutation while polling for client disconnect.

    FastAPI does not cancel endpoint tasks on disconnect, and a clear-way
    mutation (``on_busy="clear"``) may hold the creature's consumer while
    it settles the busy obstacles. Poll the connection; on disconnect,
    cancel the mutation — the agent releases its hold on cancellation —
    and return without a body (the client is gone). Failures raised before
    a disconnect propagate unchanged.
    """
    task = asyncio.ensure_future(operation)
    try:
        while not task.done():
            await asyncio.wait({task}, timeout=_DISCONNECT_POLL_S)
            if task.done():
                break
            if await request.is_disconnected():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                logger.info(
                    "History mutation cancelled: client disconnected",
                    operation=operation_name,
                    session_id=session_id,
                    creature_id=creature_id,
                )
                return None
    except BaseException:
        # The handler itself was cancelled (e.g. shutdown): never orphan the
        # mutation, or it would keep the creature's consumer held.
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        raise
    return task.result()


def _mutation_conflict(exc: Exception) -> HTTPException:
    """Map a history-mutation failure to its HTTP 409 form.

    ``HistoryMutationConflictError`` carries a structured ``detail()`` (code,
    message, job list); any other conflict keeps the plain string detail.
    """
    if isinstance(exc, HistoryMutationConflictError):
        return HTTPException(409, exc.detail())
    return HTTPException(409, str(exc))


@router.post("/{session_id}/creatures/{creature_id}/chat")
async def chat_creature(
    session_id: str,
    creature_id: str,
    req: AgentChat,
    service: TerrariumService = Depends(get_service),
):
    """Non-streaming HTTP chat fallback — collects the streaming chunks."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    content: str | list[dict] = (
        [part.model_dump() for part in req.content]
        if req.content is not None
        else (req.message or "")
    )
    try:
        chunks: list[str] = []
        if not (isinstance(content, str) and content.strip() == "/status"):
            await require_chat_workspace(service, cid)
        async for chunk in service.chat(cid, content):
            chunks.append(chunk)
        return {"response": "".join(chunks)}
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.post(
    "/{session_id}/creatures/{creature_id}/regenerate",
    response_model=BranchMutationResponse,
)
async def regenerate_creature(
    session_id: str,
    creature_id: str,
    req: RegenerateRequest | None = None,
    request_id: str | None = Header(default=None, alias="X-Request-ID"),
    service: TerrariumService = Depends(get_service),
    request: Request = None,  # noqa: B008
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    turn_index = req.turn_index if req is not None else None
    branch_view = req.branch_view if req is not None else None
    request_id = request_id or (req.request_id if req is not None else None)
    on_busy = req.on_busy if req is not None else "reject"
    target = (
        UserMessageSelector(**req.target.model_dump())
        if req is not None and req.target is not None
        else None
    )
    try:
        kwargs = {
            "turn_index": turn_index,
            "branch_view": branch_view,
            "request_id": request_id,
            "on_busy": on_busy,
        }
        if target is not None:
            kwargs["target"] = target
        await require_chat_workspace(service, cid)
        if on_busy == "clear":
            return await run_mutation_or_disconnect(
                request,
                service.regenerate(cid, **kwargs),
                operation_name="regenerate",
                session_id=session_id,
                creature_id=cid,
            )
        return await service.regenerate(cid, **kwargs)
    except (NotFoundError, KeyError) as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except WorkspaceMoveError:
        raise
    except (ConflictError, ValueError) as exc:
        logger.warning(
            "regenerate refused",
            operation="regenerate",
            session_id=session_id,
            creature_id=cid,
            error=str(exc),
        )
        raise _mutation_conflict(exc) from exc


@router.post(
    "/{session_id}/creatures/{creature_id}/messages/{msg_idx}/edit",
    response_model=BranchMutationResponse,
)
async def edit_creature_message(
    session_id: str,
    creature_id: str,
    msg_idx: int,
    req: MessageEdit,
    request_id: str | None = Header(default=None, alias="X-Request-ID"),
    service: TerrariumService = Depends(get_service),
    request: Request = None,  # noqa: B008
):
    if isinstance(req.content, list):
        content: str | list[dict] = [
            part.model_dump(exclude_unset=True) if hasattr(part, "model_dump") else part
            for part in req.content
        ]
    else:
        content = req.content
    cid = await resolve_creature_id(service, creature_id, session_id)
    request_id = request_id or req.request_id
    try:
        target = UserMessageSelector(**req.target.model_dump()) if req.target else None
        kwargs = {
            "turn_index": req.turn_index,
            "user_position": req.user_position,
            "branch_view": req.branch_view,
            "request_id": request_id,
            "on_busy": req.on_busy,
        }
        if target is not None:
            kwargs["target"] = target
        await require_chat_workspace(service, cid)
        if req.on_busy == "clear":
            return await run_mutation_or_disconnect(
                request,
                service.edit_message(cid, msg_idx, content, **kwargs),
                operation_name="edit_message",
                session_id=session_id,
                creature_id=cid,
            )
        edited = await service.edit_message(cid, msg_idx, content, **kwargs)
        return edited
    except (NotFoundError, KeyError) as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except WorkspaceMoveError:
        raise
    except (ConflictError, ValueError) as exc:
        logger.warning(
            "edit_message refused",
            operation="edit_message",
            session_id=session_id,
            creature_id=cid,
            error=str(exc),
        )
        raise _mutation_conflict(exc) from exc


@router.post("/{session_id}/creatures/{creature_id}/messages/{msg_idx}/rewind")
async def rewind_creature(
    session_id: str,
    creature_id: str,
    msg_idx: int,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        await service.rewind(cid, msg_idx)
        return {"status": "rewound"}
    except (NotFoundError, KeyError) as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except WorkspaceMoveError:
        raise
    except (ConflictError, ValueError) as exc:
        logger.warning(
            "rewind refused",
            operation="rewind",
            session_id=session_id,
            creature_id=cid,
            error=str(exc),
        )
        raise _mutation_conflict(exc) from exc


@router.get("/{session_id}/creatures/{creature_id}/history")
async def creature_history(
    session_id: str,
    creature_id: str,
    since_event_id: int | None = None,
    paged: bool = True,
    stream: str = "events",
    limit: int = 400,
    before: str | None = None,
    after: str | None = None,
    history_id: str | None = None,
    shared_paths: bool = False,
    around: str | None = None,
    service: TerrariumService = Depends(get_service),
):
    """Return one bounded history page for a creature or channel tab.

    Unbounded full-log reads (``paged=false`` or ``limit=0``) are rejected.
    ``shared_paths=true`` sends each branch path once, beside the events.
    While the creature cannot answer, it is what its session file here has.
    Numeric ``since_event_id`` is rejected; use opaque before/after cursors.
    """
    try:
        require_bounded_history_page(paged=paged, limit=limit)
    except HistoryPagingError as exc:
        raise HTTPException(400, str(exc)) from exc
    if since_event_id is not None:
        raise HTTPException(400, "paged history uses after, not since_event_id")
    page = await _paged_history(
        service,
        session_id,
        creature_id,
        stream=stream,
        limit=limit,
        before=before,
        after=after,
        history_id=history_id,
        options={"shared_paths": True} if shared_paths else {},
        around=around,
    )
    return await json_response(page)


async def _paged_history(
    service: TerrariumService,
    session_id: str,
    creature_id: str,
    *,
    stream: str,
    limit: int,
    before: str | None,
    after: str | None,
    history_id: str | None,
    options: dict[str, Any],
    around: str | None = None,
) -> dict[str, Any]:
    """Build a bounded paged history slice for the ``paged=true`` mode.

    Channel tabs route through the ``ch:`` prefix and are paged from the
    channel message log; channels are never given a numeric ``since_event_id``
    cursor, and ``around`` finds the page of one message id. Event/snapshot
    streams forward to the service so remote and multi-node adapters page at the
    record's home node.
    """
    if creature_id.startswith("ch:"):
        if stream not in ("events", "channel"):
            raise HTTPException(400, "channel target requires channel stream")
        try:
            return await service.channel_history_page(
                session_id,
                creature_id[3:],
                limit=limit,
                before=before,
                after=after,
                history_id=history_id,
                **({"around": around} if around else {}),
            )
        except KeyError as exc:
            raise HTTPException(404, error_text(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    if stream not in ("events", "snapshot"):
        raise HTTPException(400, f"unsupported paged stream {stream!r}")
    wanted = {
        "stream": stream,
        "limit": limit,
        "before": before,
        "after": after,
        "history_id": history_id,
        **options,
    }
    try:
        return await read_creature(
            service,
            session_id,
            creature_id,
            lambda cid: service.chat_history_page(cid, **wanted),
            lambda copy: copy.page(**wanted),
        )
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{session_id}/creatures/{creature_id}/history/detail")
async def creature_history_detail(
    session_id: str,
    creature_id: str,
    stream: str,
    ref: str,
    history_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Retrieve a full history record identified by an opaque detail token."""
    try:
        if creature_id.startswith("ch:"):
            detail = await service.channel_history_detail(
                session_id,
                creature_id[3:],
                stream=stream,
                ref=ref,
                history_id=history_id,
            )
        else:
            record = {"stream": stream, "ref": ref, "history_id": history_id}
            detail = await read_creature(
                service,
                session_id,
                creature_id,
                lambda cid: service.chat_history_detail(cid, **record),
                lambda copy: copy.detail(**record),
            )
    except ConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (NotFoundError, KeyError) as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await json_response(detail)


@router.get("/{session_id}/creatures/{creature_id}/events/{event_id}")
async def creature_event(
    session_id: str,
    creature_id: str,
    event_id: int,
    service: TerrariumService = Depends(get_service),
):
    """Lazy single-event fetch: full tool/subagent output on expand.

    History payloads carry bounded ``output_preview`` strings; the client
    calls this to load the full ``output``/``result`` of one event.
    """
    try:
        event = await read_creature(
            service,
            session_id,
            creature_id,
            lambda cid: service.node_call(
                "creatures.event",
                {"creature_id": cid, "event_id": event_id},
                creature=cid,
            ),
            lambda copy: copy.event(event_id),
        )
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    return await json_response(event)


@router.get("/{session_id}/creatures/{creature_id}/calls/{job_id}")
async def creature_call(
    session_id: str,
    creature_id: str,
    job_id: str,
    which: dict[str, Any] = Depends(asked_call),
    service: TerrariumService = Depends(get_service),
):
    """One call with all of its arguments and its result, or a piece of its whole output."""
    try:
        call = await read_creature(
            service,
            session_id,
            creature_id,
            lambda cid: service.node_call(
                "creatures.call",
                {"creature_id": cid, "job_id": job_id, **which},
                creature=cid,
            ),
            lambda copy: copy.call(job_id, **which),
        )
    except (NotFoundError, KeyError) as exc:
        raise HTTPException(404, error_text(exc)) from exc
    return await json_response(call)


@router.get("/{session_id}/creatures/{creature_id}/branches")
async def creature_branches(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        branches = await service.chat_branches(cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    return await json_response(branches)
