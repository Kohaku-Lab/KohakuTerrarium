"""Persistence artifacts — serve files from a session's artifacts dir.

The ``/{session_name}/artifacts/{filepath:path}`` path preserves the public URL
when this router is mounted under ``/api/sessions``.
"""

import asyncio
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from urllib.parse import unquote

from fastapi import Depends, Request

from kohakuterrarium.api.answers.file_answer import file_answer
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.small_picture import small_answer
from kohakuterrarium.errors import (
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.given import given_in
from kohakuterrarium.studio.attach.workspace.source import file_here
from kohakuterrarium.studio.persistence.artifacts.folder import (
    resolve_artifact_file,
    resolve_artifacts_dir,
)
from kohakuterrarium.studio.persistence.artifacts.source import from_its_machine
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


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
        if not folders.reaches(session_name, folder, fuzzy):
            continue
        try:
            artifacts = resolve_artifacts_dir(
                session_name, folder, isolated=True, partial=fuzzy
            )
            if contained and not artifacts.resolve().is_relative_to(folder.resolve()):
                raise InvalidRequestError("path escapes session namespace")
            return resolve_artifact_file(artifacts, decoded)
        except NotFoundError as exc:
            missing = exc
    for artifacts in _in_given_copies(session_name, folders):
        try:
            return resolve_artifact_file(artifacts, decoded)
        except NotFoundError:
            continue
    raise missing


def _in_given_copies(session_name: str, folders: SessionFolders) -> Iterator[Path]:
    """The artifacts of the caller's copies whose addresses still name ``session_name``."""
    for index, row in folders.placed():
        if session_name in given_in(row).get("names", ()):
            yield artifacts_folder(index.path_of(row["filename"]))


@router.get("/{session_name}/artifacts/{filepath:path}")
async def get_session_artifact(
    session_name: str,
    filepath: str,
    request: Request,
    small: bool = False,
    folders: SessionFolders = Depends(get_session_folders),
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
):
    """Serve a session artifact while enforcing directory containment.

    ``filepath`` is relative to ``<session>.artifacts/``. Absolute paths and
    traversal outside that directory are rejected by resolution. A file that a
    session of another machine has just made is read there or on a machine that had
    the session before; while that one is away, the answer says so. ``small`` asks
    for a picture as large as a card shows it; what cannot be made small comes whole.
    """
    decoded = unquote(filepath)
    try:
        found = await asyncio.to_thread(
            _resolve_artifact, session_name, decoded, folders
        )
    except NotFoundError:
        saved = await asyncio.to_thread(folders.exact, session_name)
        source = saved and await from_its_machine(service(), saved, decoded)
        if not source:
            raise
        return file_answer(source, request.headers)
    if small and (answer := await asyncio.to_thread(small_answer, found)):
        return answer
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
