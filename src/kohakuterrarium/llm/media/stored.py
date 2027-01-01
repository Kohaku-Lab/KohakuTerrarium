"""Resolve and safely write session-local binary artifacts.

Artifacts live in a folder beside the session file, see :func:`artifacts_folder`.
"""

import hashlib
import os
import re
import shutil
import threading
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

from kohakuterrarium.errors import (
    ArtifactDeletedError,
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.utils.config_dir import MIRRORED_SESSIONS
from kohakuterrarium.utils.file.atomic import read_all, write_atomic
from kohakuterrarium.utils.file.computer import make_folder_in
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.file.versioned import lasting_path, version_in_name

# The small file that stays where the user deleted an artifact ends its name so. It
# says which content was deleted, when that is known.
DELETED_SUFFIX = ".deleted"
# Files on their way in, below the artifact folder they belong to.
INCOMING_FOLDER = ".incoming"
# Conversations of sub-agents on their way into the session, in the same place.
INCOMING_RUNS = ".incoming-runs"
# The content of deleted artifacts that the user may bring back, below their folder.
KEPT_FOLDER = ".kept"

_FIRST_RETRY_SECONDS = 0.05
_LAST_RETRY_SECONDS = 10.0
# Held where a file and its mark change together.
_marking = threading.Lock()


class FileState(NamedTuple):
    """Tells a file's present content from an earlier one."""

    size: int
    # Whole milliseconds, which every filesystem here keeps.
    modified: int


def state(path: Path) -> FileState:
    """The state of the file at ``path``."""
    found = path.stat()
    return FileState(found.st_size, found.st_mtime_ns // 1_000_000)


def is_incoming(name: str) -> bool:
    """Whether ``name``, in an artifact folder, is none of the session's artifacts.

    It is still on its way in, or what is kept of a deleted one.
    """
    return name.partition("/")[0] in (INCOMING_FOLDER, INCOMING_RUNS, KEPT_FOLDER)


def carried_name(path: str, creature: str = "") -> str:
    """The artifact name of a file that came along from ``path`` of another machine.

    ``creature`` says whose it is when several have another file at that path.
    """
    whole = f"{creature}\n{path}" if creature else path
    last = re.split(r"[\\/]", path)[-1]
    plain = re.sub(r"[^\w.-]", "_", last)[-80:]
    return (
        f"carried/{hashlib.sha256(whole.encode()).hexdigest()[:32]}/{plain or 'file'}"
    )


def carried_file(folder: Path, path: str, creature: str = "") -> Path | None:
    """The file in the artifact ``folder`` that came along from ``path``, however it is quoted.

    That of ``creature`` goes before one that is not said to be anybody's.
    """
    for whose in dict.fromkeys((creature, "")):
        for name in dict.fromkeys((path, unquote(path))):
            found = folder / carried_name(name, whose)
            if found.is_file():
                return found
    return None


def resolve_artifact_relpath(filename: str) -> Path:
    """Reject traversal and absolute paths; return a clean relative path.

    The final resolved path still requires containment validation to reject
    symlink-based escapes.
    """
    if not filename:
        raise ValueError("artifact filename must be non-empty")
    p = Path(filename)
    if p.is_absolute():
        raise ValueError(f"artifact filename must be relative: {filename!r}")
    parts = p.parts
    if any(part in ("..", "") for part in parts):
        raise ValueError(f"artifact filename contains traversal: {filename!r}")
    return p


def artifacts_folder(session_path: Path) -> Path:
    """The ``.artifacts/`` dir of a session file, whether or not it exists.

    ``s.kohakutr`` has ``s.artifacts``, and a file of a newer format beside it
    ``s.kohakutr.artifacts``.
    """
    newer = version_in_name(session_path) > 0
    stem = lasting_path(session_path.name) if newer else session_path.stem
    return session_path.with_name(f"{stem}.artifacts")


def saved_artifacts(session_name: str, session_dir: Path) -> Path | None:
    """The artifacts folder of a session in ``session_dir`` by its name, if it is there.

    It may be there before the session file, and after it.
    """
    if Path(session_name).name != session_name:
        return None
    names = (f"{session_name}.kohakutr.artifacts", f"{session_name}.artifacts")
    mirrored = session_dir / MIRRORED_SESSIONS
    folders = (session_dir / name for name in names)
    found = (*folders, mirrored / f"{session_name}.artifacts")
    return next((folder for folder in found if folder.is_dir()), None)


def artifacts_dir_for(session_path: Path) -> Path:
    """Return (and create) the ``<stem>.artifacts/`` dir for a session file."""
    target = artifacts_folder(session_path)
    make_folder_in(target, target.parent)
    return target


def _folder_before_upgrade(artifacts: Path) -> Path | None:
    """The artifacts folder of the session file that ``artifacts``' was made from."""
    stem = artifacts.name.removesuffix(".kohakutr.artifacts")
    if stem == artifacts.name:
        return None
    older = real_path(artifacts.with_name(f"{stem}.artifacts"))
    return older if older.parent == real_path(artifacts).parent else None


def has_artifacts(session_path: Path) -> bool:
    """Whether the session file has artifacts, its own or those from before an upgrade."""
    artifacts = artifacts_folder(session_path)
    older = _folder_before_upgrade(artifacts)
    return artifacts.is_dir() or (older is not None and older.is_dir())


def resolve_artifact_file(artifacts: Path, filepath: str) -> Path:
    """Resolve an existing artifact without allowing traversal or symlink escapes.

    A file made before the session was upgraded to a newer format is found too.
    Raises :class:`ArtifactDeletedError` for one the user deleted.
    """
    if not filepath:
        raise InvalidRequestError("empty filepath")
    rel = Path(filepath)
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise InvalidRequestError("invalid filepath")
    candidate = real_path(artifacts / rel)
    try:
        candidate.relative_to(real_path(artifacts))
    except ValueError:
        raise InvalidRequestError("path escapes artifacts")
    if was_deleted(artifacts, filepath):
        raise ArtifactDeletedError("the user deleted this file")
    if candidate.is_file():
        return candidate
    older = _folder_before_upgrade(artifacts)
    if older is None:
        raise NotFoundError("artifact not found")
    return resolve_artifact_file(older, filepath)


def artifact_target(artifacts_dir: Path, filename: str) -> Path:
    """Where ``filename`` is written below ``artifacts_dir``.

    Raises ``ValueError`` for lexical traversal and for resolved symlink escapes.
    """
    safe_rel = resolve_artifact_relpath(filename)
    path = artifacts_dir / safe_rel
    resolved = real_path(path)
    art_root = real_path(artifacts_dir)
    try:
        resolved.relative_to(art_root)
    except ValueError:
        raise ValueError(f"artifact path escapes artifacts_dir: {filename!r}")
    return path


def write_artifact_bytes(artifacts_dir: Path, filename: str, data: bytes) -> Path:
    """Write ``data`` to ``artifacts_dir/<filename>`` safely."""
    path = artifact_target(artifacts_dir, filename)
    make_folder_in(path.parent, artifacts_dir.parent)
    with _marking:
        write_atomic(path, data)
        _mark_of(path).unlink(missing_ok=True)
    return path


def put_artifact(artifacts_dir: Path, filename: str, complete: Path) -> None:
    """Move the file ``complete`` to ``artifacts_dir/<filename>``.

    A mark deletes the file it stands for, and a file ends its mark.
    """
    path = artifact_target(artifacts_dir, filename)
    make_folder_in(path.parent, artifacts_dir.parent)
    with _marking:
        complete.replace(path)
        if not filename.endswith(DELETED_SUFFIX):
            _mark_of(path).unlink(missing_ok=True)
            return
    _remove_marked(path.with_name(path.name.removesuffix(DELETED_SUFFIX)))


def _mark_of(path: Path) -> Path:
    return path.with_name(path.name + DELETED_SUFFIX)


def was_deleted(artifacts_dir: Path, filename: str) -> bool:
    """Whether the user deleted this artifact and nothing wrote it again.

    Its emptied file may still be there, for as long as somebody reads it.
    """
    try:
        path = artifacts_dir / resolve_artifact_relpath(filename)
    except ValueError:
        return False
    return _mark_of(path).is_file()


def deleted_state(artifacts_dir: Path, filename: str) -> FileState | None:
    """The state a deleted artifact had, None when that is not known."""
    try:
        mark = _mark_of(artifact_target(artifacts_dir, filename))
        said = read_all(mark, encoding="ascii")
        size, modified = map(int, said.split())
    except (OSError, ValueError):
        return None
    return FileState(size, modified)


def delete_artifact_file(
    artifacts_dir: Path,
    filename: str,
    known: FileState | None = None,
    *,
    keep: bool = False,
) -> Path:
    """Delete an artifact; returns the small file that says so in its place.

    ``known`` is the state it had on the machine that deleted it first. With ``keep``
    its content stays aside for :func:`return_artifact_file`.
    """
    path = artifact_target(artifacts_dir, filename)
    mark = _mark_of(path)
    make_folder_in(mark.parent, artifacts_dir.parent)
    with _marking:
        # One that was deleted before may still lie there, emptied.
        holds = path.is_file() and (not mark.is_file() or state(path).size > 0)
        if known is None and not mark.is_file() and path.is_file():
            known = state(path)
        if known is not None or not mark.is_file():
            mark.write_text(" ".join(map(str, known or ())), "ascii")
        if keep and holds:
            _keep_aside(path, artifact_target(artifacts_dir / KEPT_FOLDER, filename))
    _remove_marked(path)
    return mark


def _keep_aside(path: Path, kept: Path) -> None:
    kept.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.replace(kept)
    except PermissionError:
        # Windows moves no file that somebody reads.
        shutil.copyfile(path, kept)


def is_returnable(artifacts_dir: Path, filename: str) -> bool:
    """Whether an artifact is there, or was deleted and its content is kept."""
    if not was_deleted(artifacts_dir, filename):
        return True
    return artifact_target(artifacts_dir / KEPT_FOLDER, filename).is_file()


def return_artifact_file(artifacts_dir: Path, filename: str) -> Path | None:
    """Put a deleted artifact back; None when it is there already.

    It counts as written now, so that every copy of the session takes it again.
    """
    if not was_deleted(artifacts_dir, filename):
        return None
    kept = artifact_target(artifacts_dir / KEPT_FOLDER, filename)
    os.utime(kept)
    put_artifact(artifacts_dir, filename, kept)
    return artifact_target(artifacts_dir, filename)


def _remove_marked(path: Path, pause: float = _FIRST_RETRY_SECONDS) -> None:
    """Remove a file that has a mark.

    One that Windows keeps for a reader is emptied, and removed once it is free.
    """
    with _marking:
        if not _mark_of(path).is_file():
            return
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            with suppress(OSError):
                os.truncate(path, 0)
    later = min(pause * 2, _LAST_RETRY_SECONDS)
    again = threading.Timer(pause, _remove_marked, (path, later))
    again.daemon = True
    again.start()
