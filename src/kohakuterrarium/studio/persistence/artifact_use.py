"""How much the artifacts of a session are, and whether other sessions may show them."""

import os
import shutil
from collections.abc import Iterable, Iterator
from contextlib import suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.target import SUCCESSOR_KEY
from kohakuterrarium.session.store.records.artifacts import (
    DELETED_SUFFIX,
    artifacts_folder,
    is_incoming,
    was_deleted,
)
from kohakuterrarium.studio.persistence.viewer.paths import (
    all_session_files,
    normalize_session_stem,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_KEYS = (
    "session_id",
    "lineage",
    "parent_session_ids",
    "forked_children",
    "cluster_members",
    SUCCESSOR_KEY,
)


class Relations:
    """The names of one saved session, and those of the sessions it records."""

    def __init__(self, path: Path) -> None:
        meta = read_session_meta(path, keys=_KEYS)
        fork = (meta.get("lineage") or {}).get("fork") or {}
        made = [
            *(meta.get("forked_children") or ()),
            *((meta.get(SUCCESSOR_KEY) or {}).get("targets") or ()),
        ]
        self.names = _known(normalize_session_stem(path), meta.get("session_id"))
        self.parents = _known(
            fork.get("parent_session_id"),
            _stem(fork.get("parent_path")),
            *(meta.get("parent_session_ids") or ()),
        )
        self.copies = [Path(one["path"]) for one in made if one.get("path")]
        self.others = _known(
            *(one.get("session_id") for one in made),
            *map(normalize_session_stem, self.copies),
            *(one.get("sid") for one in meta.get("cluster_members") or ()),
        )

    @property
    def related(self) -> set[str]:
        return (self.parents | self.others) - self.names


def _known(*names: Any) -> set[str]:
    return {str(name) for name in names if name}


def _stem(path: Any) -> str:
    return normalize_session_stem(Path(path)) if path else ""


def shown_elsewhere(targets: list[Path]) -> bool:
    """Whether another saved session may show an artifact of these session files.

    Forks, merged, split and team sessions may name files of each other. The
    answer is also True when that cannot be told.
    """
    if not any(has_files(artifacts_folder(path)) for path in targets):
        return False
    return is_shared(targets)


def is_shared(targets: list[Path]) -> bool:
    """Whether another saved session is related to the one with these files.

    The answer is also True when that cannot be told.
    """
    try:
        return _is_related(targets)
    except Exception as exc:
        logger.warning("unknown who shows the artifacts of a session", error=str(exc))
        return True


def count_files(paths: Iterable[Path]) -> tuple[int, int]:
    """How many artifacts sessions have, and what they take on the disk.

    One that a session has beside its older file as well is one artifact.
    """
    found: set[tuple[str, str]] = set()
    size = 0
    for path in {*paths}:
        folder = artifacts_folder(path)
        for file in session_files_in(folder):
            try:
                size += file.stat().st_size
            except OSError:
                continue
            found.add((session_key(path), file.relative_to(folder).as_posix()))
    return len(found), size


def session_files_in(folder: Path) -> Iterator[Path]:
    """The files of a session in its artifact folder.

    The records KT keeps of the pages, marks of deleted files, and what is still on
    its way in are left out.
    """
    for root, _folders, files in os.walk(folder):
        place = Path(root).relative_to(folder).as_posix()
        if place == "apps/widgets" or is_incoming(place):
            continue
        for name in files:
            if not name.endswith(DELETED_SUFFIX):
                yield Path(root) / name


def files_gone_on(older: Path, newer: Path) -> list[Path]:
    """The files of the folder ``older`` that a session has in ``newer`` since its upgrade.

    One the user deleted there counts too.
    """
    names = (
        (path, path.relative_to(older).as_posix()) for path in session_files_in(older)
    )
    return [
        path
        for path, name in names
        if (newer / name).is_file() or was_deleted(newer, name)
    ]


def remove_gone_on(older: Path, files: Iterable[Path]) -> None:
    """Delete ``files`` of the folder ``older``, and the folder when it has no other."""
    for path in files:
        path.unlink(missing_ok=True)
    if older.is_dir() and not any(session_files_in(older)):
        shutil.rmtree(older)


def has_files(folder: Path) -> bool:
    """Whether an artifact folder holds more than what is still on its way in."""
    return any(
        files and not is_incoming(Path(root).relative_to(folder).as_posix())
        for root, _folders, files in os.walk(folder)
    )


def remove_incoming(folder: Path) -> None:
    """Remove from an artifact folder what is still on its way in."""
    for item in list(folder.iterdir()) if folder.is_dir() else ():
        if is_incoming(item.name):
            shutil.rmtree(item, ignore_errors=True)
    with suppress(OSError):  # It holds something else, or is not there.
        folder.rmdir()


def _is_related(targets: list[Path]) -> bool:
    own = [Relations(path) for path in targets]
    names = set().union(*(one.names for one in own))
    related = set().union(*(one.related for one in own)) - names
    gone = {path.resolve() for path in targets}
    if any(
        path.exists() and path.resolve() not in gone
        for one in own
        for path in one.copies
    ):
        return True
    folders = {path.parent for path in targets}
    roots = {one.parent if one.name == "mirror" else one for one in folders}
    found = {path for root in roots for path in all_session_files(root)}
    others = [Relations(path) for path in found if path.resolve() not in gone]
    if any(one.names & (names | related) or one.related & names for one in others):
        return True
    # A session between this one and another may have been deleted before.
    present = names.union(*(one.names for one in others))
    return bool(related - present) and any(
        one.parents - one.names - present for one in others
    )


__all__ = [
    "Relations",
    "count_files",
    "files_gone_on",
    "has_files",
    "is_shared",
    "remove_gone_on",
    "remove_incoming",
    "session_files_in",
    "shown_elsewhere",
]
