"""Delete a saved session, and the copy of it on the machine that ran it.

The deletion of a copy on another machine is a note in the session folder until
that machine has done it, so it also happens after a restart of this computer.
"""

import os
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import (
    HOST_SHELF,
    MessageShelf,
    ShelfLine,
)
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.session.sync import SAVED_PATHS_FILE
from kohakuterrarium.studio.persistence.artifact_use import (
    count_files,
    is_shared,
    shown_elsewhere,
)
from kohakuterrarium.studio.persistence.store import (
    default_session_dir,
    delete_session_files,
    session_targets_of,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem

_LINE = "deletions"
_HOST = "_host"


@dataclass(frozen=True)
class WorkerCopy:
    """A session of another machine: the machine and its ids of the session."""

    node: str
    session_ids: tuple[str, ...]
    artifacts: bool = False
    number: int | None = None


@dataclass(frozen=True)
class Deletion:
    """What was deleted, and the copy on another machine that still has to go.

    ``artifacts`` is ``none`` without such files, else ``deleted`` or ``kept``.
    ``desks_left`` counts the desktops that should have gone and did not.
    """

    files: tuple[Path, ...]
    artifacts: str
    worker: WorkerCopy | None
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
    folders = {artifacts_folder(path) for path in targets}
    counts = [count_files(folder) for folder in folders]
    copy = worker_copy(targets, session_dir)
    return {
        "files": sum(count for count, _size in counts),
        "bytes": sum(size for _count, size in counts),
        "shown_elsewhere": is_shared(targets) if copy else shown_elsewhere(targets),
        "pearls": sum(_pages(folder) for folder in folders),
        "node": copy.node if copy else "",
        "session_ids": list(copy.session_ids) if copy else [],
    }


def session_ids(targets: Collection[Path]) -> set[str]:
    """The ids that the sessions in these files gave themselves."""
    metas = (read_session_meta(path, keys=("session_id",)) for path in targets)
    return {str(one) for meta in metas if (one := meta.get("session_id"))}


def _pages(folder: Path) -> int:
    return sum(1 for _ in folder.glob("apps/widgets/*.json"))


def worker_copy(targets: Collection[Path], session_dir: Path) -> WorkerCopy | None:
    """The copy that another machine has of the session with these files."""
    nodes = [read_session_meta(p, keys=("on_node",)).get("on_node") for p in targets]
    node = next((str(one) for one in nodes if one and one != _HOST), "")
    if not node:
        return None
    mirror = session_dir / "mirror"
    files = {path.resolve() for path in targets}
    ids = {
        session_id
        for session_id, path in PathList(mirror / SAVED_PATHS_FILE).items()
        if path.resolve() in files
    }
    ids |= {normalize_session_stem(p) for p in targets if p.parent.name == mirror.name}
    return WorkerCopy(node, tuple(sorted(ids))) if ids else None


def delete_saved(
    session_name: str, session_dir: Path | None = None, *, artifacts: bool = False
) -> Deletion:
    """Delete the files of a session, and note the copy on another machine.

    With ``artifacts`` its pictures, videos and other files go too, except when
    another saved session may show them.
    """
    session_dir = session_dir or default_session_dir()
    targets = session_targets_of(session_name, session_dir)
    copy = worker_copy(targets, session_dir) if targets else None
    also = artifacts and copy is not None and not is_shared(targets)
    folders = [folder for p in targets if _any(folder := artifacts_folder(p))]
    files = delete_session_files(session_name, session_dir, artifacts=artifacts)
    left = any(_any(folder) for folder in folders)
    if files and copy is not None:
        copy = _noted(WorkerCopy(copy.node, copy.session_ids, also), session_dir)
    return Deletion(
        tuple(files),
        "none" if not folders else "kept" if left else "deleted",
        copy if files else None,
    )


def _any(folder: Path) -> bool:
    return any(files for _root, _folders, files in os.walk(folder))


def _noted(copy: WorkerCopy, session_dir: Path) -> WorkerCopy:
    note = asdict(copy)
    del note["number"]
    with _notes(session_dir) as notes:
        return WorkerCopy(**note, number=notes.put(note))


def waiting_copies(session_dir: Path, node: str = "") -> list[WorkerCopy]:
    """The copies that still have to be deleted, on ``node`` or on any machine."""
    with _notes(session_dir) as notes:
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
        with _notes(session_dir) as notes:
            notes.take_off(copy.number)


@contextmanager
def _notes(session_dir: Path) -> Iterator[ShelfLine]:
    shelf = MessageShelf(session_dir / HOST_SHELF)
    try:
        yield shelf.line(_LINE)
    finally:
        shelf.close()


__all__ = [
    "Deletion",
    "WorkerCopy",
    "copy_deleted",
    "delete_saved",
    "describe_deletion",
    "session_ids",
    "waiting_copies",
    "worker_copy",
]
