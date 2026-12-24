"""``kt config moved``: where folders are that were moved, for the paths KT saved."""

import os
import sys

from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.moved import (
    is_absolute,
    pure_path,
    tell_moved,
    told,
)


def moved_cli(old: str, new: str) -> int:
    """Remember that the folder ``old`` is at ``new``; without them, list what is known.

    ``old`` for both forgets it.
    """
    if not old:
        return _show()
    if not new:
        both = "Name both: where the folder was, and where it is now."
        print(say(both), file=sys.stderr)
        return 1
    # The old place may be one of another system, which is no path here.
    was = old if is_absolute(old) else os.path.abspath(coerce_fs_path(old))
    now = was if new == old else os.path.abspath(coerce_fs_path(new))
    if now != was and not os.path.isdir(now):
        print(say("There is nothing at {path}.", path=now), file=sys.stderr)
        return 1
    tell_moved(str(pure_path(was)), str(pure_path(now)))
    return _show()


def _show() -> int:
    moved = told()
    if not moved:
        print(say("KT was told of no moved folder."))
    for old, new in moved.items():
        print(f"{old}\n  -> {new}")
    return 0
