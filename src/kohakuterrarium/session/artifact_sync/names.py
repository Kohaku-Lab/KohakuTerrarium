"""Which files an artifact folder holds, in names and times both ends can compare."""

from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.llm.media.stored import (
    INCOMING_FOLDER,
    FileState,
    is_incoming,
    state,
    was_deleted,
)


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
        if is_incoming(name) or was_deleted(folder, name):
            continue
        try:
            files[name] = state(folder / name)
        except (FileNotFoundError, NotADirectoryError):
            # Also below a file that has the name of a folder, which Windows calls missing.
            continue
    return files


__all__ = ["INCOMING_FOLDER", "FileState", "folder_files", "state"]
