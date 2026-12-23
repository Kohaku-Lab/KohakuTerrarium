"""Session artifact filesystem serving (generated images, etc.).

Resolves session artifact directories and files while keeping transport
response handling outside the persistence layer.
"""

import re
from pathlib import Path

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    resolve_artifact_file as resolve_artifact_file,
)
from kohakuterrarium.studio.persistence.store import resolve_session_path_default
from kohakuterrarium.studio.persistence.viewer.paths import (
    all_session_files,
    resolve_session_path,
)

# A content hash or random id in a file name: the same name is the same file.
_UNIQUE_NAME = re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?:[0-9a-f]{32})?(?![0-9a-f])")


def resolve_artifacts_dir(
    session_name: str,
    session_dir: Path,
    *,
    isolated: bool = False,
    partial: bool = True,
) -> Path:
    """Return a session's sibling ``.artifacts`` directory.

    The directory may exist before the session file is finalized, so direct
    artifact-directory lookup precedes session-path resolution. ``isolated``
    keeps that resolution in ``session_dir``; ``partial=False`` takes exact names.
    """
    if Path(session_name).name != session_name:
        raise NotFoundError("session artifacts not found")
    direct = session_dir / f"{session_name}.artifacts"
    if direct.is_dir():
        return direct
    session_path = (
        resolve_session_path(session_name, session_dir, partial=partial)
        if isolated
        else resolve_session_path_default(session_name)
    )
    if session_path is not None:
        sibling = session_path.parent / f"{session_path.stem}.artifacts"
        if sibling.is_dir():
            return sibling
    raise NotFoundError("session artifacts not found")


def find_copied_artifact(filepath: str, session_dir: Path) -> Path:
    """An artifact of a session that is gone, from a session that was copied from it.

    A fork, split or merge has the files, but its messages name the first session.
    """
    if _UNIQUE_NAME.search(filepath):
        for session in all_session_files(session_dir):
            try:
                return resolve_artifact_file(artifacts_folder(session), filepath)
            except NotFoundError:
                continue
    raise NotFoundError("artifact not found")
