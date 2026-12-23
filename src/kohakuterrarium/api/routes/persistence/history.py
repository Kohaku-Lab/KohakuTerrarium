"""Persistence history — read-only on-disk history per target.

Paths use ``/{session_name}/history[/{target}]`` so mounting under
``/api/sessions`` preserves the public URLs.

A running session is asked of the node that writes it; a saved one is read from
its file in a worker thread. HTTP history target reads are always a bounded page;
``paged=false`` and ``limit=0`` return 400.
"""

import asyncio
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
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
from kohakuterrarium.studio.persistence.live import SessionNotLiveError, ask_live
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


async def _resolve_saved_path(session_name: str, folders: SessionFolders) -> Path:
    """Resolve a saved session path or raise 404 when it is unknown."""
    path = await asyncio.to_thread(folders.find, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    return path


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
        store = SessionStore(path)
        return history_page_from_store(
            store,
            session_id=store.session_id,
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
    store = SessionStore(path)
    try:
        return history_detail(store, target, session_id=store.session_id, **kwargs)
    finally:
        store.close(update_status=False)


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
    try:
        record = {"stream": stream, "ref": ref, "history_id": history_id}
        try:
            return await ask_live(
                service,
                "sessions.history_detail",
                session_name,
                target=target,
                **record,
            )
        except SessionNotLiveError:
            path = await _resolve_saved_path(session_name, folders)
        return await asyncio.to_thread(_saved_history_detail, path, target, **record)
    except ConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (NotFoundError, KeyError) as exc:
        raise HTTPException(404, error_text(exc)) from exc
    except HistoryPagingError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{session_name}/history")
async def get_session_history_index(
    session_name: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Return session metadata and available read-only history targets."""
    try:
        return await ask_live(service, "sessions.history_index", session_name)
    except SessionNotLiveError:
        path = await _resolve_saved_path(session_name, folders)
    return await asyncio.to_thread(history_index_payload, path)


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
        try:
            return await ask_live(
                service, "sessions.history_page", session_name, target=target, **page
            )
        except SessionNotLiveError:
            path = await _resolve_saved_path(session_name, folders)
        return await asyncio.to_thread(_saved_history_page, path, target, **page)
    except HistoryPagingError as exc:
        raise HTTPException(400, str(exc)) from exc
