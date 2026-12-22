"""Persistence artifacts — serve files from a session's artifacts dir.

The ``/{session_name}/artifacts/{filepath:path}`` path preserves the public URL
when this router is mounted under ``/api/sessions``.
"""

import asyncio
import mimetypes
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from kohakuterrarium.api.content_headers import untrusted_content_headers
from kohakuterrarium.api.deps import resolve_request_session_dir
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.persistence import store as persistence_store
from kohakuterrarium.studio.persistence.artifacts import (
    resolve_artifact_file,
    resolve_artifacts_dir,
)

router = APIRouter()


def _resolve_artifact(session_name: str, decoded: str):
    """Resolve an artifact directory and candidate in one synchronous unit.

    Both operations inspect the filesystem, so grouping them requires only one
    event-loop-to-worker handoff.
    """
    artifacts = resolve_artifacts_dir(session_name, persistence_store._session_dir())
    return resolve_artifact_file(artifacts, decoded)


@router.get("/{session_name}/artifacts/{filepath:path}")
async def get_session_artifact(session_name: str, filepath: str):
    """Serve a session artifact while enforcing directory containment.

    ``filepath`` is relative to ``<session>.artifacts/``. Absolute paths and
    traversal outside that directory are rejected by resolution. Filesystem
    inspection runs in a worker thread, while ``FileResponse`` handles streaming
    without blocking the event loop.
    """
    decoded = unquote(filepath)
    candidate = await asyncio.to_thread(_resolve_artifact, session_name, decoded)
    mime = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
    return FileResponse(
        candidate, media_type=mime, headers=untrusted_content_headers(mime)
    )


@router.get("/{session_name}/artifact-path/{filepath:path}")
async def get_session_artifact_path(
    session_name: str,
    filepath: str,
    session_dir: Path = Depends(resolve_request_session_dir),
) -> dict[str, str]:
    """Report the absolute local path of a session artifact.

    The desktop shell drags artifacts out of the window as files by this path.
    Resolution is confined to the request's session namespace.
    """
    decoded = unquote(filepath)
    candidate = await asyncio.to_thread(
        _resolve_artifact_path, session_name, decoded, session_dir
    )
    return {"path": str(candidate)}


def _resolve_artifact_path(session_name: str, decoded: str, session_dir: Path) -> Path:
    """Resolve an artifact within an explicit session namespace."""
    if (
        not session_name
        or any(c in session_name for c in "/\\:*?[]")
        or session_name in (".", "..")
    ):
        raise InvalidRequestError("invalid session name")
    artifacts = resolve_artifacts_dir(session_name, session_dir, isolated=True)
    try:
        artifacts.resolve().relative_to(session_dir.resolve())
    except ValueError:
        raise InvalidRequestError("path escapes session namespace")
    return resolve_artifact_file(artifacts, decoded)
