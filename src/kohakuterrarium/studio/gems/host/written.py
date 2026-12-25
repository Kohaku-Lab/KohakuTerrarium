"""Which files of the folders a Gems looks after were written since it looked."""

import time
from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.studio.gems.talk.wake_text import Written
from kohakuterrarium.utils.file.walk import iter_matching_files_stat
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So long one folder is read at most.
LONGEST_S = 3.0


def written_since(folders: Iterable[str], since: float) -> list[Written]:
    """One entry per folder that is there, newest file first (requires blocking).

    What git ignores is left out. A folder too large to read in time is told only
    with what was found in it, and not at all when that is nothing.
    """
    found = []
    for folder in map(Path, folders):
        try:
            one = _in_folder(folder, since) if folder.is_dir() else None
        except OSError as exc:
            logger.info("A folder was not read", folder=str(folder), error=str(exc))
            continue
        if one is not None:
            found.append(one)
    return found


def _in_folder(folder: Path, since: float) -> Written | None:
    files, until = [], time.monotonic() + LONGEST_S
    for path, stat in iter_matching_files_stat(folder, "**/*"):
        if stat is not None and stat.st_mtime >= since:
            files.append((stat.st_mtime, path.relative_to(folder).as_posix()))
        if time.monotonic() > until:
            if not files:
                return None
            break
    return Written(str(folder), sorted(files, reverse=True))


__all__ = ["written_since"]
