"""Check and resume a saved session on this computer."""

import asyncio
import os
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api.caller.work_folders import WorkFolders
from kohakuterrarium.api.routes.persistence.resume.artifacts import bringing_pictures
from kohakuterrarium.api.routes.persistence.resume.limits import (
    HOST_NODE,
    ResumeFolders,
    ask_for_legacy_folder,
    limit_resume,
)
from kohakuterrarium.api.routes.persistence.resume.preflight_metadata import (
    MetadataReader,
    read_local_preflight,
)
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.own.resuming import is_unread
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.images import MissingResumeImagesError
from kohakuterrarium.session.store.workspace_move import read_resume_workspace_meta
from kohakuterrarium.studio.persistence.resume.rest import wait_for_the_rest
from kohakuterrarium.studio.persistence.resume.resume import (
    resume_session as studio_resume,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY, parse_manifest
from kohakuterrarium.terrarium.resume.resume import prepare_resume_workspace
from kohakuterrarium.terrarium.resume.workspace import (
    WorkspaceResumeError,
    folders_not_asked,
    plan_workspace_resume,
    preflight_session_workspaces,
    preflight_to_dict,
    preflight_workspace_resume,
)
from kohakuterrarium.terrarium.resume.workspace_move import preview_workspace_move
from kohakuterrarium.terrarium.service.service import TerrariumService


async def preflight_here(
    work: WorkFolders,
    path: Path,
    *,
    pwd: str | None = None,
    overrides: dict[str, str] | None = None,
    metadata_reader: MetadataReader | None = None,
) -> dict[str, Any]:
    """Whether a saved session can resume here in the caller's folders."""
    chosen = await limit_resume(
        work,
        path,
        service=None,
        node=HOST_NODE,
        pwd=pwd,
        overrides=overrides,
        choose=True,
    )
    reader = partial(
        read_resume_workspace_meta,
        preview=preview_workspace_move,
        reader=metadata_reader or read_session_meta,
    )
    try:
        preflight = await read_local_preflight(
            preflight_session_workspaces, path, metadata_reader=reader
        )
    except WorkspaceResumeError as exc:
        raise _workspace_error(exc, 409) from exc
    if preflight is None:
        meta = await read_local_preflight(reader, path)
        unread = not chosen.pwd and await asyncio.to_thread(is_unread, path, meta)
        found = _legacy(meta.get("pwd"), chosen.pwd, unread=unread)
        return ask_for_legacy_folder(found, chosen)
    replacements = chosen.overrides
    if chosen.pwd is not None:
        replacements = {member.creature_id: chosen.pwd for member in preflight.members}
    if replacements or chosen.closed:
        meta = await read_local_preflight(reader, path)
        unread = await asyncio.to_thread(folders_not_asked, path, meta)
        raw_manifest = meta.get(MANIFEST_KEY)
        assert isinstance(raw_manifest, dict)
        manifest = parse_manifest(raw_manifest)
        if not replacements:
            preflight = preflight_workspace_resume(manifest, chosen.closed, unread)
            return {"legacy": False, **preflight_to_dict(preflight)}
        try:
            plan = plan_workspace_resume(
                manifest,
                replacements,
                allow_valid_targets=chosen.pwd is not None,
                closed_members=chosen.closed,
                unread=unread,
            )
        except WorkspaceResumeError as exc:
            raise _workspace_error(exc, 422) from exc
        preflight = preflight_workspace_resume(plan.manifest, unread=unread)
    return {"legacy": False, **preflight_to_dict(preflight)}


def _legacy(
    saved_pwd: str | None, chosen_pwd: str | None, *, unread: bool = False
) -> dict[str, Any]:
    """The preflight of a session saved without a manifest."""
    folder = chosen_pwd or saved_pwd
    ready = unread or bool(folder and os.path.isdir(folder))
    gap = {
        "gap_id": "legacy",
        "saved_pwd": saved_pwd,
        "status": "invalid" if saved_pwd else "missing",
        "creature_ids": [],
    }
    return {
        "legacy": True,
        "ready": ready,
        "members": [],
        "gaps": [] if ready else [gap],
    }


async def check_here(path: Path, chosen: ResumeFolders) -> None:
    """Raise when a saved session cannot resume here in ``chosen`` folders."""
    try:
        await asyncio.to_thread(
            prepare_resume_workspace,
            path,
            pwd=chosen.pwd,
            workspace_overrides=chosen.overrides,
            closed_members=chosen.closed,
        )
    except WorkspaceResumeError as exc:
        status = 409 if exc.code.value == "unresolved" else 422
        raise _workspace_error(exc, status) from exc
    except SessionNotResumableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


async def resume_here(
    service: TerrariumService,
    request: Any,
    path: Path,
    chosen: ResumeFolders,
    *,
    work: WorkFolders,
    image_repair_confirmation: str | None = None,
    member_id: str | None = None,
) -> Session:
    """Resume a saved session on this computer, also one a worker ran before.

    The caller settles the mirror. ``member_id`` names the session in an error of a
    team.
    """
    mirror = getattr(service, "mirror", None)
    await wait_for_the_rest(service, path)
    await bringing_pictures(service, mirror, work, path, HOST_NODE)()
    if mirror is not None:
        saved_id = normalize_session_stem(path)
        mirror.release(saved_id)
        mirror.hand_over(saved_id, HOST_NODE, by=request)
    try:
        return await studio_resume(
            service,
            path,
            pwd_override=chosen.pwd,
            workspace_overrides=chosen.overrides,
            closed_members=chosen.closed,
            missing_images="error",
            image_repair_confirmation=image_repair_confirmation,
        )
    except MissingResumeImagesError as exc:
        detail = exc.detail
        if member_id is not None:
            detail = {**detail, "node": HOST_NODE, "member_id": member_id}
        raise HTTPException(status_code=409, detail=detail) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _workspace_error(exc: WorkspaceResumeError, status: int) -> HTTPException:
    detail = {"code": exc.code.value, "message": str(exc)}
    return HTTPException(status_code=status, detail=detail)


__all__ = ["check_here", "preflight_here", "resume_here"]
