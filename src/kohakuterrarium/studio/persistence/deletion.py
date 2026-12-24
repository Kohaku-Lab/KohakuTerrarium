"""Delete a saved session, and the copies of it on the machines that ran it.

The deletion of a copy on another machine is a note in the session folder until
that machine has done it, so it also happens after a restart of this computer.
"""

from collections.abc import Collection
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import host_line
from kohakuterrarium.session.machines import MACHINE_KEYS, MIRROR_FOLDER, workers_of
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.pearls.shelf import pearls_of_file
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.damage import shows_damage
from kohakuterrarium.session.resume.target import current_file
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.session.sync import SAVED_PATHS_FILE
from kohakuterrarium.studio.persistence.artifact_use import (
    count_files,
    has_files,
    is_shared,
    shown_elsewhere,
)
from kohakuterrarium.studio.persistence.store import (
    default_session_dir,
    delete_session_files,
    session_targets_of,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_LINE = "deletions"


@dataclass(frozen=True)
class WorkerCopy:
    """A session of another machine: the machine and its ids of the session."""

    node: str
    session_ids: tuple[str, ...]
    artifacts: bool = False
    number: int | None = None


@dataclass(frozen=True)
class Deletion:
    """What was deleted, and the copies on other machines that still have to go.

    ``artifacts`` is ``none`` without such files, else ``deleted`` or ``kept``.
    ``desks_left`` counts the desktops that should have gone and did not.
    """

    files: tuple[Path, ...]
    artifacts: str
    workers: tuple[WorkerCopy, ...]
    desks_left: int = 0


def describe_deletion(
    session_name: str, session_dir: Path | None = None
) -> dict[str, Any] | None:
    """What deleting a session concerns; ``None`` when there is no such session.

    ``shown_elsewhere`` says that another session may show its files, so they stay.
    """
    session_dir = session_dir or default_session_dir()
    targets = session_targets_of(session_name, session_dir)
    if not targets:
        return None
    files, size = count_files(targets)
    copies = worker_copies(targets, session_dir)
    nodes = [copy.node for copy in copies]
    return {
        "files": files,
        "bytes": size,
        "shown_elsewhere": is_shared(targets) if copies else shown_elsewhere(targets),
        "pearls": len(set().union(*map(_pearl_ids, targets))),
        "node": ", ".join(nodes),
        "nodes": nodes,
        "session_ids": list(copies[0].session_ids) if copies else [],
    }


def session_ids(targets: Collection[Path]) -> set[str]:
    """The ids that the sessions in these files gave themselves."""
    metas = (_meta(path, ("session_id",)) for path in targets)
    return {str(one) for meta in metas if (one := meta.get("session_id"))}


def _meta(path: Path, keys: tuple[str, ...]) -> dict[str, Any]:
    """The metadata of a session; only its name is known when the file is damaged."""
    try:
        return read_session_meta(path, keys=keys)
    except Exception as exc:
        if not shows_damage(exc):
            raise
        return {"session_id": normalize_session_stem(path)}


def _pearl_ids(path: Path) -> set[str]:
    try:
        return {pearl["pearl_id"] for pearl in pearls_of_file(path)}
    except Exception as exc:  # noqa: BLE001 - the count is only shown
        logger.info("pearls not counted", path=str(path), error=str(exc))
        return set()


def worker_copies(targets: Collection[Path], session_dir: Path) -> list[WorkerCopy]:
    """The copies that other machines have of the session with these files.

    The machine that ran it last comes first.
    """
    used = {current_file(path) for path in targets}
    metas = [_meta(path, MACHINE_KEYS) for path in used]
    nodes = dict.fromkeys(str(one) for meta in metas for one in workers_of(meta))
    if not nodes:
        return []
    mirror = session_dir / MIRROR_FOLDER
    files = {path.resolve() for path in targets}
    ids = {
        session_id
        for session_id, path in PathList(mirror / SAVED_PATHS_FILE).items()
        if path.resolve() in files
    }
    ids |= {normalize_session_stem(p) for p in targets if p.parent.name == mirror.name}
    return [WorkerCopy(node, tuple(sorted(ids))) for node in nodes] if ids else []


def delete_saved(
    session_name: str,
    session_dir: Path | None = None,
    *,
    artifacts: bool = False,
    shared: bool | None = None,
) -> Deletion:
    """Delete the files of a session, and note the copies on other machines.

    With ``artifacts`` its pictures, videos and other files go too, except when
    another saved session may show them, which ``shared`` says when it is known.
    """
    session_dir = session_dir or default_session_dir()
    targets = session_targets_of(session_name, session_dir)
    copies = worker_copies(targets, session_dir) if targets else []
    if artifacts and copies and shared is None:
        shared = is_shared(targets)
    also = artifacts and bool(copies) and not shared
    folders = [folder for p in targets if has_files(folder := artifacts_folder(p))]
    files = delete_session_files(
        session_name, session_dir, artifacts=artifacts, shared=shared
    )
    left = any(has_files(folder) for folder in folders)
    noted = [
        _noted(WorkerCopy(copy.node, copy.session_ids, also), session_dir)
        for copy in (copies if files else ())
    ]
    return Deletion(
        tuple(files),
        "none" if not folders else "kept" if left else "deleted",
        tuple(noted),
    )


def _noted(copy: WorkerCopy, session_dir: Path) -> WorkerCopy:
    note = asdict(copy)
    del note["number"]
    with host_line(session_dir, _LINE) as notes:
        return WorkerCopy(**note, number=notes.put(note))


def waiting_copies(session_dir: Path, node: str = "") -> list[WorkerCopy]:
    """The copies that still have to be deleted, on ``node`` or on any machine."""
    with host_line(session_dir, _LINE) as notes:
        found = [
            WorkerCopy(
                str(one.message.get("node") or ""),
                tuple(one.message.get("session_ids") or ()),
                bool(one.message.get("artifacts")),
                one.number,
            )
            for one in notes.everything()
        ]
    return [one for one in found if not node or one.node == node]


def copy_deleted(session_dir: Path, copy: WorkerCopy) -> None:
    """Drop the note of a copy that its machine has deleted."""
    if copy.number is not None:
        with host_line(session_dir, _LINE) as notes:
            notes.take_off(copy.number)


__all__ = [
    "Deletion",
    "WorkerCopy",
    "copy_deleted",
    "delete_saved",
    "describe_deletion",
    "session_ids",
    "waiting_copies",
    "worker_copies",
]
