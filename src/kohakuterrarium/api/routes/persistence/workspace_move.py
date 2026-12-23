"""Move a session to a project root."""

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.live_paths import live_store_entry
from kohakuterrarium.api.routes.persistence.open_sessions import (
    build_open_session_rows,
    cluster_groups,
)
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.api.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.errors import NotFoundError, WorkspaceMoveError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.studio.persistence import workspace_move as move
from kohakuterrarium.studio.persistence.projects.ops import build_view, live_locations
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


class MoveSession(BaseModel):
    project_id: str


def _resolve(service, folder, name, project_id, user_id):
    rows = build_open_session_rows(service, folder)
    row = next(
        (
            r
            for r in rows
            if name in (r["id"], r.get("runtime_id"), r.get("saved_name"))
        ),
        None,
    )
    engine = host_engine_or_none(service)
    if row and (runtime_id := row.get("runtime_id")):
        move.clear_live_error(engine, runtime_id)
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
    running = live_store_entry(service, session_name) is not None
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
    )
    runtime_id = row.get("runtime_id") if row else None
    saved_name = (row.get("saved_name") if row else None) or session_name
    path = resolve_session_path_in(saved_name, session_dir)
    indexed = index.get(path.name) if path else None
    source_node = normalize_node((row or indexed or {}).get("node_id"))
    engine = host_engine_or_none(service)
    if runtime_id and len(cluster_groups(service).get(runtime_id, ())) > 1:
        move.require_movable("mixed_node_unsupported")
    if source_node:
        move.require_movable("remote_node_unsupported")
    if root.node != source_node:
        raise WorkspaceMoveError(
            "cross_node_move", "The target project is on a different node"
        )
    pwd = move.validate_target(await work.check(root.path))
    entry = live_store_entry(service, runtime_id or saved_name)
    if runtime_id or entry:
        graph_id = entry[0] if entry else runtime_id
        creatures = move.live_creatures(engine, graph_id)
        move.require_movable(
            move.live_reason(source_node, creatures, persisted=bool(entry))
        )
        store = entry[1]
        if Path(store.path).resolve().parent != session_dir.resolve():
            raise NotFoundError("Session not found")
        immediate = all(move.is_idle(c.agent) for c in creatures)
        state = move.start_live_move(engine, graph_id, store, index, creatures, pwd)
        if immediate:
            await asyncio.shield(state.task)
        return JSONResponse(
            {
                "pwd": pwd,
                "project": root.ref(),
                "pwd_change_pending": state.pending,
                "pwd_change_error": state.error,
            },
            status_code=202 if state.pending else 200,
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
