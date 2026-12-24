"""Persistence artifacts — serve files from a session's artifacts dir.

The ``/{session_name}/artifacts/{filepath:path}`` path preserves the public URL
when this router is mounted under ``/api/sessions``.
"""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request

from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.file_answer import file_answer
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.errors import (
    InvalidRequestError,
    NotFoundError,
    WorkspaceFileError,
)
from kohakuterrarium.session.machines import MACHINE_KEYS, workers_of
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    was_deleted,
)
from kohakuterrarium.studio.attach.workspace.machine import pace_from
from kohakuterrarium.studio.attach.workspace.source import (
    FileSource,
    file_here,
    file_in_parts,
)
from kohakuterrarium.studio.persistence.artifacts import (
    resolve_artifact_file,
    resolve_artifacts_dir,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


def _resolve_artifact(
    session_name: str,
    decoded: str,
    folders: SessionFolders,
    *,
    contained: bool = False,
) -> Path:
    """Find an artifact in the folders open to the caller, their own first.

    ``contained`` refuses an artifact directory that leads out of its folder.
    """
    missing = NotFoundError("session artifacts not found")
    for folder, fuzzy in folders.attempts():
        try:
            artifacts = resolve_artifacts_dir(
                session_name, folder, isolated=True, partial=fuzzy
            )
            if contained and not artifacts.resolve().is_relative_to(folder.resolve()):
                raise InvalidRequestError("path escapes session namespace")
            return resolve_artifact_file(artifacts, decoded)
        except NotFoundError as exc:
            missing = exc
    raise missing


def _machines(saved: Path, name: str) -> list[str]:
    """The workers that may have the artifact ``name`` of a session (blocking).

    None once the user deleted it.
    """
    if was_deleted(artifacts_folder(saved), name):
        return []
    return workers_of(read_session_meta(saved, keys=MACHINE_KEYS))


async def _from_its_machine(
    service: TerrariumService, saved: Path, name: str
) -> FileSource | None:
    """An artifact that has not reached this server, from a machine that ran the session.

    ``None`` when none of them has it. Raises when one that may is not connected.
    """
    if not hasattr(service, "connected_nodes"):
        return None
    session_id = normalize_session_stem(saved)
    away = ""
    for node in await asyncio.to_thread(_machines, saved, name):
        if node not in service.connected_nodes():
            away = away or node
            continue
        ask = partial(_ask, service, node, session_id, name)
        try:
            return await file_in_parts(ask, pace_from(service, node))
        except NotFoundError:
            continue
    if away:
        raise WorkspaceFileError(
            "away", f"This file is on {away}, which is not connected"
        )
    return None


async def _ask(
    service: TerrariumService,
    node: str,
    session_id: str,
    name: str,
    offset: int,
    size: int,
) -> dict[str, Any]:
    args = {"session_id": session_id, "name": name, "offset": offset, "size": size}
    return await service.node_call("files.session_part", args, node=node)


@router.get("/{session_name}/artifacts/{filepath:path}")
async def get_session_artifact(
    session_name: str,
    filepath: str,
    request: Request,
    folders: SessionFolders = Depends(get_session_folders),
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
):
    """Serve a session artifact while enforcing directory containment.

    ``filepath`` is relative to ``<session>.artifacts/``. Absolute paths and
    traversal outside that directory are rejected by resolution. A file that a
    session of another machine has just made is read there or on a machine that had
    the session before; while that one is away, the answer says so.
    """
    decoded = unquote(filepath)
    try:
        found = await asyncio.to_thread(
            _resolve_artifact, session_name, decoded, folders
        )
    except NotFoundError:
        saved = await asyncio.to_thread(folders.exact, session_name)
        source = saved and await _from_its_machine(service(), saved, decoded)
        if not source:
            raise
        return file_answer(source, request.headers)
    return file_answer(await asyncio.to_thread(file_here, found), request.headers)


@router.get("/{session_name}/artifact-path/{filepath:path}")
async def get_session_artifact_path(
    session_name: str,
    filepath: str,
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, str]:
    """Report the absolute local path of a session artifact.

    The desktop shell drags artifacts out of the window as files by this path.
    Resolution is confined to the folders open to the caller.
    """
    if any(c in session_name for c in "/\\:*?[]") or session_name in ("", ".", ".."):
        raise InvalidRequestError("invalid session name")
    decoded = unquote(filepath)
    candidate = await asyncio.to_thread(
        partial(_resolve_artifact, contained=True), session_name, decoded, folders
    )
    return {"path": str(candidate)}
