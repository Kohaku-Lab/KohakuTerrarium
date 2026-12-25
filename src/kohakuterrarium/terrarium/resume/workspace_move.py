"""Validate and apply workspace moves for stopped sessions."""

import os
from dataclasses import replace
from pathlib import Path

from kohakuterrarium.core.config.foreign.parts import folder_part
from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.readonly.target import reject_retired_writer
from kohakuterrarium.session.store.workspace_move import (
    commit_workspace_move,
    was_notified,
)
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    manifest_to_dict,
    parse_manifest,
)
from kohakuterrarium.terrarium.resume.workspace_eligibility import saved_reason
from kohakuterrarium.utils.limits import current_limits

_REASONS = {
    "external_creature_unsupported": "External creature state cannot be moved safely",
    "mixed_node_unsupported": "The session spans multiple nodes",
    "mixed_workspace_unsupported": "The session spans multiple working directories",
    "sandbox_pinned": "A locked sandbox pins the session workspace",
    "workspace_unavailable": "The saved workspace cannot be safely reconstructed",
}


def require_movable(reason: str | None) -> None:
    if reason:
        raise WorkspaceMoveError(reason, _REASONS[reason])


def validate_target(path: str) -> str:
    if not Path(path).is_dir():
        raise WorkspaceMoveError(
            "target_missing", "The target project root does not exist"
        )
    return path


def require_changed(old: list[str], pwd: str) -> None:
    key = _path_key(pwd)
    if old and all(p and _path_key(p) == key for p in old):
        raise WorkspaceMoveError(
            "pwd_unchanged", "The session is already at the project root"
        )


def _path_key(path: str) -> str:
    return os.path.normcase(os.path.expanduser(path.strip())).rstrip(os.sep)


def workspace_notice(old_pwd: str, pwd: str) -> str:
    return f"[system] The working folder changed from {old_pwd or '(none)'} to {pwd}"


def _move_manifest(manifest, pwd: str, *, revision: int):
    return manifest_to_dict(
        replace(
            manifest,
            creatures=tuple(replace(c, pwd=pwd) for c in manifest.creatures),
            revision=revision,
        )
    )


def preview_workspace_move(meta: dict, state: dict, pwd: str) -> dict:
    if not Path(pwd).is_dir() or saved_reason(meta, state):
        return meta
    updated = {**meta, "pwd": pwd}
    if raw := meta.get(MANIFEST_KEY):
        manifest = parse_manifest(raw)
        updated[MANIFEST_KEY] = _move_manifest(
            manifest, pwd, revision=manifest.revision
        )
    return updated


def move_saved(store, pwd: str, *, settling: bool = False) -> None:
    reject_retired_writer(store)
    meta = store.load_meta()
    require_movable(saved_reason(meta, store.state))
    updates = {}
    if raw := meta.get(MANIFEST_KEY):
        manifest = parse_manifest(raw)
        workspaces = {c.name: c.pwd for c in manifest.creatures}
        updates[MANIFEST_KEY] = _move_manifest(
            manifest, pwd, revision=manifest.revision + 1
        )
    else:
        workspaces = {
            name: str(meta.get("pwd") or "") for name in meta.get("agents") or ["agent"]
        }
    notes = {
        name: workspace_notice(old, pwd)
        for name, old in workspaces.items()
        if not settling or not was_notified(store, name, pwd)
    }
    if notes or not settling:
        require_changed(list(workspaces.values()), pwd)
    if not settling:
        vouch(store, [folder_part(pwd)], limited=current_limits() is not None)
    commit_workspace_move(store, pwd, updates, notes)


def settle_saved_move(store, pwd: str) -> None:
    require_movable(saved_reason(store.load_meta(), store.state))
    validate_target(pwd)
    move_saved(store, pwd, settling=True)
