"""Move a session to a project root."""

import asyncio
from contextlib import suppress

from fastapi import Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.lists.open_sessions import (
    build_open_session_rows,
    cluster_groups,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.api.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.errors import NotFoundError, WorkspaceMoveError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence import workspace_move as move
from kohakuterrarium.studio.persistence.live import (
    SessionNotLiveError,
    ask_live,
    live_facts,
)
from kohakuterrarium.studio.persistence.projects.ops import build_view, live_locations
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class MoveSession(BaseModel):
    project_id: str


async def _is_running(service: TerrariumService, name: str) -> bool:
    try:
        await ask_live(service, "sessions.path", name)
    except SessionNotLiveError:
        return False
    return True


def _resolve(service, folder, name, project_id, user_id, facts):
    rows = build_open_session_rows(service, folder, facts)
    row = next(
        (
            r
            for r in rows
            if name in (r["id"], r.get("runtime_id"), r.get("saved_name"))
        ),
        None,
    )
    index = get_session_index_default(folder)
    root = build_view(index, user_id=user_id, live=live_locations(rows)).get(project_id)
    if root is None:
        raise NotFoundError("Target project not found")
    return row, index, root


def _move_stopped(path, index, pwd):
    store = SessionStore(path, writer_lock=True)
    try:
        move.clear_saved_error(store)
        move.move_saved(store, index, pwd)
    finally:
        store.close(update_status=False)


@router.put("/{session_name}/project")
async def move_session(
    session_name: str,
    body: MoveSession,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
    work: WorkFolders = Depends(get_work_folders),
):
    running = await _is_running(service, session_name)
    session_dir = (
        folders.own
        if running
        else await asyncio.to_thread(folders.folder_of, session_name)
    )
    row, index, root = await asyncio.to_thread(
        _resolve,
        service,
        session_dir,
        session_name,
        body.project_id,
        user.id if user else None,
        await live_facts(service),
    )
    runtime_id = row.get("runtime_id") if row else None
    if runtime_id:
        with suppress(SessionNotLiveError):
            await ask_live(service, "sessions.clear_move_error", runtime_id)
    saved_name = (row.get("saved_name") if row else None) or session_name
    path = resolve_session_path_in(saved_name, session_dir)
    # Of a stopped team the part moves whose folder is that of the session.
    indexed = index.home_of(normalize_session_stem(path)) if path else None
    if indexed and not runtime_id:
        saved_name = indexed["name"]
        path = resolve_session_path_in(saved_name, session_dir)
    source_node = normalize_node((row or indexed or {}).get("node_id"))
    if runtime_id and len(cluster_groups(service).get(runtime_id, ())) > 1:
        move.require_movable("mixed_node_unsupported")
    if source_node:
        move.require_movable("remote_node_unsupported")
    if root.node != source_node:
        raise WorkspaceMoveError(
            "cross_node_move", "The target project is on a different node"
        )
    pwd = move.validate_target(await work.check(root.path))
    if runtime_id or await _is_running(service, saved_name):
        state = await ask_live(
            service,
            "sessions.move",
            runtime_id or saved_name,
            pwd=pwd,
            session_dir=str(session_dir),
        )
        return JSONResponse(
            {
                "pwd": pwd,
                "project": root.ref(),
                "pwd_change_pending": state["pending"],
                "pwd_change_error": state["error"],
            },
            status_code=202 if state["pending"] else 200,
        )
    if path is None:
        raise NotFoundError("Session not found")
    await asyncio.to_thread(_move_stopped, path, index, pwd)
    return {
        "pwd": pwd,
        "project": root.ref(),
        "pwd_change_pending": False,
        "pwd_change_error": None,
    }
