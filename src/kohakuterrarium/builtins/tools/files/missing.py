"""What a file tool says about a path that is not there: where such a file is."""

import asyncio
import os
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.file.listing import FOLD, shown_folder, shown_path
from kohakuterrarium.utils.file.walk import Watch, walk_files

_MAX_NAMED = 5
# A look below the working folder ends after so many files or seconds.
_LOOK_FILES = 20_000
_LOOK_SECONDS = 1.0


def folder_not_found(path: str, context: Any) -> str:
    """The error of a search in a folder that does not exist."""
    text = f"Path not found: {path}"
    folder = getattr(context, "working_dir", None)
    return f"{text} (working folder: {Path(folder).as_posix()})" if folder else text


def refused(path: str, error: OSError) -> str:
    """What a tool answers when this computer does not let it use ``path``."""
    return str(computer_refusal(error, path) or error)


async def file_not_found(
    path: str, file_path: Path, context: Any, what: str = "File"
) -> str:
    """The error for ``path``, with the files of its name.

    Those the conversation knows come first. Only without any, a short look below the
    working folder is taken.
    """
    text = f"{what} not found: {path}"
    folder = getattr(context, "working_dir", None)
    if folder is None:
        return text
    if known := _known(file_path.name, file_path, context):
        named = _listed(_nearest_first(known, path), folder)
        return f"{text}. Known files of that name: {named}"
    found, whole = await asyncio.to_thread(_look, file_path.name, Path(folder), context)
    below = f"below {shown_folder(folder, folder)}"
    if found:
        named = _listed(_nearest_first(found, path), folder)
        return f"{text}. Files of that name {below}: {named}"
    if whole:
        return f"{text}. There is no file of that name {below}."
    return f"{text}. A short look {below} found no file of that name."


def other_files(path: str, file_path: Path, context: Any) -> str:
    """A line about known files that ``path`` may have meant when it was created."""
    if Path(path).is_absolute():
        return ""
    known = _known(file_path.name, file_path, context)
    fitting = [one for one in known if _ends_as_written(one, path)]
    if not fitting:
        return ""
    return f"\nKnown files of that name: {_listed(fitting, context.working_dir)}"


def _known(name: str, but: Path, context: Any) -> list[str]:
    known = getattr(context, "known_files", None)
    if known is None:
        return []
    found = (one for one in known.with_name(name) if Path(one) != but)
    guard = context.path_guard
    return [str(p) for p in guard.finds(map(Path, found))] if guard else list(found)


def _nearest_first(paths: Sequence[str], path: str) -> list[str]:
    """``paths`` with those first that end as ``path`` was written."""
    return sorted(paths, key=lambda one: not _ends_as_written(one, path))


def _ends_as_written(known: str, path: str) -> bool:
    ending = os.path.normpath(path.removeprefix(FOLD))
    return os.path.normcase(known).endswith(os.path.normcase(os.sep + ending))


def _look(name: str, folder: Path, context: Any) -> tuple[list[str], bool]:
    """Files called ``name`` below ``folder``, and whether all of it was looked at."""
    watch = Watch(until=time.monotonic() + _LOOK_SECONDS)
    wanted, found = os.path.normcase(name), []
    whole = False
    for seen, path in enumerate(walk_files(folder, watch=watch), start=1):
        if os.path.normcase(path.name) == wanted:
            found.append(path)
        if len(found) > _MAX_NAMED or seen >= _LOOK_FILES or watch.over():
            break
    else:
        whole = not watch.cut
    guard = context.path_guard
    return [str(path) for path in (guard.finds(found) if guard else found)], whole


def _listed(paths: Sequence[str], folder: str | Path) -> str:
    named = [shown_path(path, folder) for path in paths[:_MAX_NAMED]]
    return ", ".join([*named, "..."] if len(paths) > _MAX_NAMED else named)


__all__ = ["file_not_found", "folder_not_found", "other_files", "refused"]
