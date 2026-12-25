"""A session file on its way: made under a hidden name, then put in its place (blocking).

A file that has the name of a session is a whole one at every moment, also after its
process was killed in the middle.
"""

import os
import shutil
import time
from collections.abc import Callable, Iterable
from contextlib import closing
from hashlib import blake2b
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.session.store.records.artifacts import (
    artifacts_dir_for,
    artifacts_folder,
)
from kohakuterrarium.session.vault.apart.process import connect_private
from kohakuterrarium.session.vault.whole import require_whole
from kohakuterrarium.utils.file.atomic import replace_file

# Not a session file name, so listings and indexes skip a copy in progress.
BUILDING_SUFFIX = ".migrating"
# One untouched for this long belongs to a process that died.
ABANDONED_SECONDS = 6 * 3600


def _mark(target: Path) -> str:
    """The part of a building file's name that says what it will become."""
    return blake2b(target.name.encode(), digest_size=8).hexdigest()


def building_name(target: Path) -> Path:
    """A new name for a file that will become ``target``; no listing shows it."""
    return target.with_name(f".{_mark(target)}-{uuid4().hex}{BUILDING_SUFFIX}")


def is_being_built(target: Path) -> bool:
    """Whether a copy that will be ``target`` lies beside it, unfinished."""
    return any(target.parent.glob(f".{_mark(target)}-*{BUILDING_SUFFIX}"))


def fold_in(path: Path) -> None:
    """Take what is still in the write-ahead log of a closed file into the file."""
    with closing(connect_private(path)) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def place(copy: Path, target: Path) -> None:
    """Give a finished copy its final name, without another file's leftovers.

    One that is not whole without its write-ahead log is refused.
    """
    require_whole(copy)
    for leftover in (*_sidecars(copy), *_sidecars(target)):
        leftover.unlink(missing_ok=True)
    replace_file(copy, target)


def discard(path: Path) -> None:
    """Remove a file on its way, with what lies beside it."""
    for leftover in (path, *_sidecars(path)):
        leftover.unlink(missing_ok=True)


def discard_abandoned(target: Path, *, held: bool = True) -> None:
    """Remove what killed processes left: of ``target`` all, of others the old.

    ``held`` says that the caller holds what ``target`` is made from, so nothing else
    is making it; otherwise only the old files of ``target`` go too.
    """
    mark = _mark(target)
    cutoff = time.time() - ABANDONED_SECONDS
    for leftover in target.parent.glob(f".*{BUILDING_SUFFIX}*"):
        try:
            own = held and leftover.name.startswith(f".{mark}-")
            if not own and leftover.stat().st_mtime >= cutoff:
                continue
            if leftover.is_dir():
                shutil.rmtree(leftover)
            else:
                leftover.unlink()
        except OSError:
            continue


def copy_artifacts(
    source: Path,
    target: Path,
    building: Path,
    *,
    leave_out: Callable[[str, list[str]], Iterable[str]] | None = None,
) -> None:
    """Copy the artifacts of ``source`` to beside ``target`` by way of ``building``.

    Versions that share one directory need no copy, and files that ``target``
    already has are kept. ``leave_out`` is an ``ignore`` of :func:`shutil.copytree`.
    """
    origin, into = artifacts_folder(source), artifacts_folder(target)
    if origin == into or not origin.is_dir():
        return
    try:
        shutil.copytree(origin, building, ignore=leave_out)
        artifacts_dir_for(target)
        for folder, _, names in os.walk(building):
            here = into / Path(folder).relative_to(building)
            here.mkdir(parents=True, exist_ok=True)
            for name in names:
                if not (here / name).exists():
                    replace_file(Path(folder) / name, here / name)
    finally:
        shutil.rmtree(building, ignore_errors=True)


def _sidecars(path: Path) -> list[Path]:
    return [Path(f"{path}{suffix}") for suffix in ("-wal", "-shm", "-journal")]


__all__ = [
    "ABANDONED_SECONDS",
    "BUILDING_SUFFIX",
    "building_name",
    "copy_artifacts",
    "discard",
    "discard_abandoned",
    "fold_in",
    "is_being_built",
    "place",
]
