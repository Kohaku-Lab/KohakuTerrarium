"""``kt config moved``: where folders are that were moved, for the paths KT saved."""

import os

from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.moved import (
    is_absolute,
    pure_path,
    tell_moved,
    told,
)


def moved_cli(old: str, new: str) -> int:
    """Remember that the folder ``old`` is at ``new``; without them, list what is known."""
    if not old:
        return _show()
    if not new:
        print(say("Name both: where the folder was, and where it is now."))
        return 1
    # The old place may be one of another system, which is no path here.
    was = old if is_absolute(old) else os.path.abspath(coerce_fs_path(old))
    now = os.path.abspath(coerce_fs_path(new))
    if not os.path.isdir(now):
        print(say("There is nothing at {path}.", path=now))
        return 1
    tell_moved(str(pure_path(was)), now)
    return _show()


def _show() -> int:
    moved = told()
    if not moved:
        print(say("KT was told of no moved folder."))
    for old, new in moved.items():
        print(f"{old}\n  -> {new}")
    return 0
