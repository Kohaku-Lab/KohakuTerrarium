"""Persistence artifacts — serve files from a session's artifacts dir.

The ``/{session_name}/artifacts/{filepath:path}`` path preserves the public URL
when this router is mounted under ``/api/sessions``.
"""

import asyncio
import mimetypes
from functools import partial
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from kohakuterrarium.api.content_headers import untrusted_content_headers
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.persistence.artifacts import (
    resolve_artifact_file,
    resolve_artifacts_dir,
)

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


@router.get("/{session_name}/artifacts/{filepath:path}")
async def get_session_artifact(
    session_name: str,
    filepath: str,
    folders: SessionFolders = Depends(get_session_folders),
):
    """Serve a session artifact while enforcing directory containment.

    ``filepath`` is relative to ``<session>.artifacts/``. Absolute paths and
    traversal outside that directory are rejected by resolution. Filesystem
    inspection runs in a worker thread, while ``FileResponse`` handles streaming
    without blocking the event loop.
    """
    decoded = unquote(filepath)
    candidate = await asyncio.to_thread(
        _resolve_artifact, session_name, decoded, folders
    )
    mime = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
    return FileResponse(
        candidate, media_type=mime, headers=untrusted_content_headers(mime)
    )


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
