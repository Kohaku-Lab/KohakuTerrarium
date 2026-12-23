"""Persistence artifacts — serve files from a session's artifacts dir.

The ``/{session_name}/artifacts/{filepath:path}`` path preserves the public URL
when this router is mounted under ``/api/sessions``.
"""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request

from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.file_answer import file_answer
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.attach.workspace.source import (
    FileSource,
    file_here,
    file_in_parts,
)
from kohakuterrarium.studio.persistence.artifacts import (
    resolve_artifact_file,
    resolve_artifacts_dir,
)
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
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


async def _where_it_runs(
    request: Request, service: TerrariumService, session_name: str, name: str
) -> FileSource | None:
    """An artifact that has not reached this server yet, from the session's machine.

    ``None`` when no machine that is connected runs the session.
    """
    mirror = getattr(request.app.state, "session_mirror", None)
    owner = mirror.owner_of(session_name) if mirror is not None else ""
    if not owner or owner not in service.connected_nodes():
        return None
    args = {"session_id": session_name, "name": name}
    return await file_in_parts(
        lambda offset: service.node_call(
            "files.session_part", {**args, "offset": offset}, node=owner
        )
    )


def _session_open_to(folders: SessionFolders, session_name: str) -> str | None:
    """The id of the saved session of exactly this name, if the caller may open it."""
    for folder, _partial in folders.attempts():
        path = resolve_session_path(session_name, folder, partial=False)
        if path is not None:
            return normalize_session_stem(path)
    return None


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
    session of another machine has just made is read there.
    """
    decoded = unquote(filepath)
    try:
        found = await asyncio.to_thread(
            _resolve_artifact, session_name, decoded, folders
        )
    except NotFoundError:
        session_id = await asyncio.to_thread(_session_open_to, folders, session_name)
        source = session_id and await _where_it_runs(
            request, service(), session_id, decoded
        )
        if not source:
            raise
        return file_answer(source)
    return file_answer(await asyncio.to_thread(file_here, found))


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
