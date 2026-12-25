"""How much the artifacts of a session are, and whether other sessions may show them."""

import os
import shutil
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.store.records.artifacts import (
    DELETED_SUFFIX,
    artifacts_folder,
    is_incoming,
    was_deleted,
)
from kohakuterrarium.studio.persistence.kin import Relations
from kohakuterrarium.studio.persistence.session_index.relations import relations_in
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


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


def shared_with_others(sessions: Sequence[Sequence[Path]]) -> list[bool]:
    """:func:`is_shared` of each of these sessions when all of them are deleted.

    Those of them that are related to each other are judged as one.
    """
    links: list[set[str]] = []
    for targets in sessions:
        try:
            own = [Relations.read(path) for path in targets]
        except Exception as exc:  # noqa: BLE001 - it is judged alone, and kept
            logger.info("relations of a session unknown", error=str(exc))
            own = []
        links.append(set().union(*(one.names | one.related for one in own)))
    answers = [True] * len(sessions)
    waiting = set(range(len(sessions)))
    while waiting:
        near, names = [], set()
        ahead = [min(waiting)]
        while ahead:
            near += ahead
            waiting -= {*ahead}
            names = names.union(*(links[at] for at in ahead))
            ahead = [at for at in waiting if links[at] & names]
        shared = is_shared([path for at in near for path in sessions[at]])
        for at in near:
            answers[at] = shared
    return answers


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
    own = [Relations.read(path) for path in targets]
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
    found = {path: one for root in roots for path, one in relations_in(root).items()}

    def is_other(fits: Callable[[Relations], Any]) -> bool:
        return any(
            fits(one) and path.resolve() not in gone for path, one in found.items()
        )

    if is_other(lambda one: one.names & (names | related) or one.related & names):
        return True
    # A session between this one and another may have been deleted before.
    present = names.union(*(one.names for one in found.values()))
    return bool(related - present) and is_other(
        lambda one: one.parents - one.names - present
    )


__all__ = [
    "count_files",
    "files_gone_on",
    "has_files",
    "is_shared",
    "remove_gone_on",
    "remove_incoming",
    "session_files_in",
    "shared_with_others",
    "shown_elsewhere",
]
