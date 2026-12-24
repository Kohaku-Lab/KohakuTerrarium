"""Which files an artifact folder holds, in names and times both ends can compare."""

from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

from kohakuterrarium.session.run_sync.marks import INCOMING_RUNS
from kohakuterrarium.session.store.records.artifacts import was_deleted

# Files on their way in, below the artifact folder they belong to.
INCOMING_FOLDER = ".incoming"


class FileState(NamedTuple):
    """Tells a file's present content from an earlier one."""

    size: int
    # Whole milliseconds, which every filesystem here keeps.
    modified: int


def state(path: Path) -> FileState:
    """The state of the file at ``path``."""
    found = path.stat()
    return FileState(found.st_size, found.st_mtime_ns // 1_000_000)


def folder_files(folder: Path, named: Iterable[str] | None) -> dict[str, FileState]:
    """The ``named`` files of ``folder`` that exist, or every file it holds.

    One that the user deleted is left out, also while its file is still there.
    """
    if named is None:
        if not folder.is_dir():
            return {}
        paths = [path for path in folder.rglob("*") if path.is_file()]
        named = [path.relative_to(folder).as_posix() for path in paths]
    files = {}
    for name in named:
        on_its_way = name.partition("/")[0] in (INCOMING_FOLDER, INCOMING_RUNS)
        if on_its_way or was_deleted(folder, name):
            continue
        try:
            files[name] = state(folder / name)
        except FileNotFoundError:
            continue
    return files


__all__ = ["INCOMING_FOLDER", "FileState", "folder_files", "state"]
