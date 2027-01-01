"""Remote workspace preflight and controller-mirror persistence helpers."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.errors import error_text
from kohakuterrarium.session.machines.holder import (
    MACHINE_KEYS,
    REMOVED_KEY,
    TEAM_KEY,
    TOLD_KEY,
    given_to,
    leave_team,
)
from kohakuterrarium.session.machines.told import note_told, restore_marks
from kohakuterrarium.session.own.resuming import is_unread, unread_folders
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.resume.held import check_in_use
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import (
    SessionIndexEntry,
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.hooks import push_index_update
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY


def _error_message(error: dict | str, fallback: str) -> str:
    if isinstance(error, dict):
        return error.get("message") or fallback
    return str(error or fallback)


_MISSING = object()
_MIRROR_KEYS = (
    "live_graph_manifest",
    "pwd",
    *MACHINE_KEYS,
    TEAM_KEY,
    REMOVED_KEY,
    "conversation_open",
    "status",
    "last_active",
)


@dataclass(frozen=True)
class RemoteMirrorSnapshot:
    path: Path
    meta: dict[str, Any]
    told: dict[str, str]
    index_row: dict[str, Any] | None


class RemoteMirrorRollbackError(RuntimeError):
    """Controller mirror rollback could not be made durable."""


def snapshot_mirror(path: Path) -> RemoteMirrorSnapshot:
    """What a saved file and its row say of its machine now. Reads both."""
    original_meta = read_session_meta(path)
    return RemoteMirrorSnapshot(
        path=path,
        meta={key: original_meta.get(key, _MISSING) for key in _MIRROR_KEYS},
        told=original_meta.get(TOLD_KEY) or {},
        index_row=get_session_index_default(listing_folder(path)).get(path.name),
    )


def persist_remote_workspace_meta(
    path: Path,
    worker_meta: dict[str, Any],
    on_node: str,
    *,
    ends: Mapping[str, int] | None = None,
    leaves_team: bool = False,
) -> RemoteMirrorSnapshot:
    """Publish worker workspace/lifecycle state to its controller mirror.

    ``ends`` counts the events the session had when it was sent to the worker. Raises
    :class:`SessionLockedError` when the session was opened elsewhere since then.
    """
    check_in_use(path)
    updates = {
        key: worker_meta[key]
        for key in (
            "live_graph_manifest",
            "pwd",
            "conversation_open",
            "status",
            "last_active",
        )
        if key in worker_meta
    }
    index = get_session_index_default(listing_folder(path))
    snapshot = snapshot_mirror(path)
    store: SessionStore | None = SessionStore(path, writer_lock=True, brief=True)
    try:
        store.meta.update(updates | given_to(store.meta, on_node, ends))
        note_told(store.meta, updates)
        if leaves_team:
            leave_team(store.meta)
        store.checkpoint()
        if push_index_update(store, index) is None:
            raise RuntimeError("session index update failed")
        store.close(update_status=False)
        store = None
    except BaseException:
        if store is not None:
            try:
                store.close(update_status=False)
            except BaseException:
                pass
        rollback_remote_workspace_meta(snapshot)
        raise
    return snapshot


def rollback_remote_workspace_meta(snapshot: RemoteMirrorSnapshot) -> None:
    """Restore the exact mirror metadata and derived index row.

    A resume may have converted the session: then its newest file is put back.
    """
    index = get_session_index_default(listing_folder(snapshot.path))
    path = current_file(snapshot.path)
    store: SessionStore | None = None
    try:
        store = SessionStore(path, writer_lock=True, brief=True)
        for key, value in snapshot.meta.items():
            if value is _MISSING:
                store.meta.pop(key, None)
            else:
                store.meta[key] = value
        restore_marks(store.meta, snapshot.told, _MIRROR_KEYS)
        store.checkpoint()
        if path != snapshot.path:
            index.delete(snapshot.path.name)
            push_index_update(store, index)
        elif snapshot.index_row is None:
            index.delete(snapshot.path.name)
        else:
            index.upsert(SessionIndexEntry.from_dict(snapshot.index_row))
        store.close(update_status=False)
        store = None
    except BaseException as exc:
        if store is not None:
            try:
                store.close(update_status=False)
            except BaseException:
                pass
        raise RemoteMirrorRollbackError(error_text(exc)) from exc


async def worker_workspace_preflight(
    host,
    path: Path,
    on_node: str,
    *,
    replacements: dict[str, str] | None = None,
    pwd_override: str | None = None,
    closed_members: list[str] | None = None,
    require_ready: bool = True,
) -> dict[str, Any]:
    """Validate saved workspaces on their execution node."""
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Session file not found")
    try:
        meta = await asyncio.to_thread(read_session_meta, path)
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Unable to read session workspace metadata: {error_text(exc)}",
        ) from exc
    resume_state = meta.get("workspace_resume_state")
    if isinstance(resume_state, dict) and resume_state.get("status") == "partial_dirty":
        raise HTTPException(
            status_code=409,
            detail={
                "code": "partial_dirty",
                "message": "Session has an incomplete workspace rollback",
            },
        )
    raw_manifest = meta.get(MANIFEST_KEY)
    if raw_manifest is None and not pwd_override:
        if await asyncio.to_thread(is_unread, path, meta):
            return {"legacy": True, "ready": True, "members": [], "gaps": []}
    unread = await asyncio.to_thread(unread_folders, path, meta)
    body = (
        {
            "manifest": raw_manifest,
            "workspace_overrides": replacements,
            "pwd_override": pwd_override,
            "closed_members": closed_members or [],
            "unread": sorted(unread),
        }
        if raw_manifest is not None
        else {"legacy_pwd": meta.get("pwd"), "pwd_override": pwd_override}
    )
    response = await host.request(
        to_node=on_node,
        namespace="terrarium.session",
        type="workspace_preflight",
        body=body,
        timeout=30.0,
    )
    if isinstance(response, dict) and "error" in response:
        raise HTTPException(
            status_code=422,
            detail=_error_message(response["error"], "Workspace preflight failed"),
        )
    result = response or {}
    planning_error = result.get("error")
    if planning_error:
        raise HTTPException(status_code=422, detail=planning_error)
    if require_ready and not result.get("ready", False):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "workspace_replacement_required",
                "message": _missing_folders(result, on_node),
                "on_node": on_node,
                **result,
            },
        )
    return result


def _missing_folders(result: dict[str, Any], node: str) -> str:
    """Which folders a worker does not have, in one sentence."""
    folders = {str(gap.get("saved_pwd") or "") for gap in result.get("gaps") or ()}
    named = ", ".join(sorted(folders - {""}))
    if not named:
        return f"No working folder is known on {node}"
    return f"The working folder is not there on {node}: {named}"


__all__ = [
    "RemoteMirrorRollbackError",
    "RemoteMirrorSnapshot",
    "persist_remote_workspace_meta",
    "rollback_remote_workspace_meta",
    "snapshot_mirror",
    "worker_workspace_preflight",
]
