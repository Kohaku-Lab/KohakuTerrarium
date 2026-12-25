"""A copy of a folder whose files KT goes on writing."""

import shutil
from collections.abc import Callable
from pathlib import Path

TRIES = 10
#: Shared memory and locks, which a kill leaves worthless and Windows does not let read.
NOT_LEFT = shutil.ignore_patterns("*-shm", "*.lock")


def copy_of_live(source: Path, target: Path, ignore: Callable = NOT_LEFT) -> None:
    """Copy ``source`` to the new folder ``target`` as a kill of KT now would leave it.

    A file that goes while it is copied, as the ``-wal`` of a database that is closed,
    has the copy made anew: the rest was read before the rows of that file moved.
    """
    for left in reversed(range(TRIES)):
        try:
            shutil.copytree(source, target, ignore=ignore)
            return
        except shutil.Error:
            shutil.rmtree(target)
            if not left:
                raise
