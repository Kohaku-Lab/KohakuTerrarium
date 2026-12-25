"""Session artifact filesystem serving (generated images, etc.).

Resolves session artifact directories and files while keeping transport
response handling outside the persistence layer.
"""

from pathlib import Path

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    resolve_artifact_file as resolve_artifact_file,
)
from kohakuterrarium.studio.persistence.store import resolve_session_path_default
from kohakuterrarium.studio.persistence.viewer.paths import resolve_session_path


def resolve_artifacts_dir(
    session_name: str,
    session_dir: Path,
    *,
    isolated: bool = False,
    partial: bool = True,
) -> Path:
    """Return a session's sibling ``.artifacts`` directory.

    The directory may exist before the session file is finalized, so direct
    artifact-directory lookup precedes session-path resolution. A session in a file
    of a newer format has the directory of that file. ``isolated``
    keeps that resolution in ``session_dir``; ``partial=False`` takes exact names.
    """
    if Path(session_name).name != session_name:
        raise NotFoundError("session artifacts not found")
    for stem in (f"{session_name}.kohakutr", session_name):
        direct = session_dir / f"{stem}.artifacts"
        if direct.is_dir():
            return direct
    session_path = (
        resolve_session_path(session_name, session_dir, partial=partial)
        if isolated
        else resolve_session_path_default(session_name)
    )
    if session_path is not None:
        sibling = artifacts_folder(session_path)
        if sibling.is_dir():
            return sibling
    # The session is deleted, and its files stayed.
    mirrored = session_dir / MIRROR_FOLDER / f"{session_name}.artifacts"
    if mirrored.is_dir():
        return mirrored
    raise NotFoundError("session artifacts not found")
