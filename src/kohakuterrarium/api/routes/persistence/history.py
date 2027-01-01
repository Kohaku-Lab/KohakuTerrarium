"""Persistence history — read-only on-disk history per target.

Paths use ``/{session_name}/history[/{target}]`` so mounting under
``/api/sessions`` preserves the public URLs.

A running session is asked of the node that writes it; a saved one is read from
its file in a worker thread, for a team those of all its machines. HTTP history target reads are always a bounded page;
``paged=false`` and ``limit=0`` return 400.
"""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.gems.coming import say_gems_coming
from kohakuterrarium.api.routes.persistence.lists.coming_rows import say_coming
from kohakuterrarium.api.routes.persistence.lists.worker_rows import standing
from kohakuterrarium.api.routes.persistence.saved_parts import (
    first_that_has,
    read_part,
    read_whole,
    whole_or_404,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import (
    ConflictError,
    NotFoundError,
    SessionError,
    SessionNotFoundError,
    error_text,
)
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.history.paging import (
    HistoryPagingError,
    require_bounded_history_page,
)
from kohakuterrarium.session.history.records import history_detail
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.history import (
    history_index_payload,
    history_page_from_store,
)
from kohakuterrarium.studio.persistence.teams.history import (
    CHANNEL,
    join_indexes,
    places_of,
    team_channel_detail,
    team_channel_page,
    with_removed,
)
from kohakuterrarium.studio.persistence.teams.teams import Part
from kohakuterrarium.studio.sessions.deleting import is_connected
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


def _saved_history_page(
    path: Path,
    target: str,
    *,
    stream: str,
    limit: int,
    before: str | None,
    after: str | None,
    history_id: str | None,
    shared_paths: bool = False,
    around: str | None = None,
) -> dict[str, Any]:
    """Build a paged history slice for a saved (on-disk) session in a worker
    thread. The store is opened and closed within this call so a failed lookup
    never leaves a Windows file handle behind."""
    path = Path(path)
    if not path.exists():
        raise SessionNotFoundError(f"Session not found: {path}")
    store: SessionStore | None = None
    try:
        store = SessionStore.open_to_read(path)
        return history_page_from_store(
            store,
            session_name=normalize_session_stem(path),
            target=target,
            stream=stream,
            limit=limit,
            before=before,
            after=after,
            history_id=history_id,
            is_processing=False,
            shared_paths=shared_paths,
            around=around,
        )
    except (NotFoundError, SessionError, HistoryPagingError):
        raise
    except Exception as e:
        raise SessionError(f"History page load failed: {e}") from e
    finally:
        if store is not None:
            store.close(update_status=False)


def _saved_history_detail(path: Path, target: str, **kwargs) -> dict:
    """Read one full record from a saved session with deterministic closure."""
    if not path.exists():
        raise SessionNotFoundError(str(path))
    store = SessionStore.open_to_read(path)
    try:
        return history_detail(store, target, **kwargs)
    finally:
        store.close(update_status=False)


async def _read_target(
    parts: list[Part],
    session_name: str,
    target: str,
    args: dict[str, Any],
    *,
    service: TerrariumService,
    operation: str,
    read: Callable[..., dict[str, Any]],
    read_channel: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    """What a session has of ``target``: in one part of its team, a channel in all."""

    def ask(part: Part, name: str, there: str) -> Any:
        whole = {"target": there, **args}
        saved = partial(read, part.path, **whole)
        if part.removed:
            return partial(asyncio.to_thread, read_whole, [part.path], saved)
        return partial(read_part, service, name, operation, whole, part.path, saved)

    if len(parts) == 1:
        return await ask(parts[0], session_name, target)()
    here = [part for part in parts if part.path is not None]
    now = [part for part in here if not part.removed]
    if target.startswith(CHANNEL) and len(now) > 1:
        paths = [part.path for part in now]
        channel = partial(read_channel, paths, target, now[0].name, **args)
        return await asyncio.to_thread(read_whole, paths, channel)
    alone = session_name if len(now) == 1 else ""
    return await first_that_has(
        [
            ask(one, one.name if one.removed else alone or one.name, there)
            for one, there in places_of(target, here)
        ]
    )


@router.get("/{session_name}/history/{target}/detail")
async def get_session_history_detail(
    session_name: str,
    target: str,
    stream: str,
    ref: str,
    history_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict:
    """Retrieve the full value for a saved or live-store history preview."""
    target = unquote(target)
    record = {"stream": stream, "ref": ref, "history_id": history_id}
    try:
        return await _read_target(
            await whole_or_404(session_name, service, folders),
            session_name,
            target,
            record,
            service=service,
            operation="sessions.history_detail",
            read=_saved_history_detail,
            read_channel=team_channel_detail,
        )
    except ConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (NotFoundError, KeyError) as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except HistoryPagingError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{session_name}/history")
async def get_session_history_index(
    session_name: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Return session metadata and available read-only history targets.

    Of a team on several machines it is that of all of them, with ``parts``
    (``{name, node_id, agents, state}``): ``state`` is ``away`` when a machine that is
    not connected may know more, ``gone`` when its part is not here. ``lifecycle`` and
    ``stop_reason`` are those of its row in the list. Who was removed from it on another
    machine is among the ``targets`` as ``<creature>@<session>``, with its name in ``names``.
    """
    every = await whole_or_404(session_name, service, folders)
    parts = [part for part in every if not part.removed]
    removed = [part for part in every if part.removed]

    live = {part.name for part in parts}

    async def index_of(part: Part, name: str) -> dict[str, Any]:
        def read() -> dict[str, Any]:
            live.discard(part.name)
            return history_index_payload(part.path)

        return await read_part(
            service, name, "sessions.history_index", {}, part.path, read
        )

    async def stands(metas: list[tuple[Part, dict[str, Any]]]) -> dict[str, Any]:
        row = {"name": parts[0].name, **standing(metas, live, service)}
        await asyncio.to_thread(say_coming, request.app, folders, [row])
        await asyncio.to_thread(say_gems_coming, request.app, folders, [row])
        return {key: row[key] for key in ("lifecycle", "stop_reason")}

    if len(parts) == 1:
        index = await index_of(parts[0], session_name)
        standing_now = await stands([(parts[0], index.get("meta") or {})])
        return with_removed(index, removed) | standing_now
    here = [part for part in parts if part.path is not None]
    found = await asyncio.gather(
        *(index_of(part, part.name) for part in here), return_exceptions=True
    )
    if all(isinstance(one, BaseException) for one in found):
        raise found[0]
    indexes = {
        part: None if isinstance(one, BaseException) else one
        for part, one in zip(here, found, strict=True)
    }
    metas = [(part, index["meta"]) for part, index in indexes.items() if index]
    joined = join_indexes(
        [(part, indexes.get(part)) for part in parts],
        partial(is_connected, service),
    )
    return with_removed(joined, removed) | await stands(metas)


@router.get("/{session_name}/history/{target}")
async def get_session_history(
    session_name: str,
    target: str,
    paged: bool = True,
    stream: str = "events",
    limit: int = 400,
    before: str | None = None,
    after: str | None = None,
    history_id: str | None = None,
    shared_paths: bool = False,
    around: str | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Return one bounded history page for an agent, root, or channel target.

    Unbounded full-log reads (``paged=false`` or ``limit=0``) are rejected.
    Channels use the ``ch:`` prefix and page the ``channel`` stream;
    there ``around`` finds the page of one message id.
    ``shared_paths=true`` sends each branch path once, beside the events.
    """
    target = unquote(target)
    page = {
        "stream": stream,
        "limit": limit,
        "before": before,
        "after": after,
        "history_id": history_id,
        "shared_paths": shared_paths,
        **({"around": around} if around else {}),
    }
    try:
        require_bounded_history_page(paged=paged, limit=limit)
        return await _read_target(
            await whole_or_404(session_name, service, folders),
            session_name,
            target,
            page,
            service=service,
            operation="sessions.history_page",
            read=_saved_history_page,
            read_channel=team_channel_page,
        )
    except HistoryPagingError as exc:
        raise HTTPException(400, str(exc)) from exc
