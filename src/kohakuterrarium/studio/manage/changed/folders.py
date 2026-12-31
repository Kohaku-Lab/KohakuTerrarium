"""What became of folders of this machine since a moment: commits and written files."""

import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.node.files.access import judge_for
from kohakuterrarium.utils.file.walk import Watch, iter_matching_files_stat
from kohakuterrarium.utils.gitview.process import GitViewError
from kohakuterrarium.utils.gitview.repo import find_repo
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So long one folder is read at most, and all of them together.
LONGEST_S, ALL_S = 3.0, 12.0
FILES_TOLD, BRANCHES_TOLD = 6, 3
# Of the log of a branch only its end is read.
_LOG_BYTES = 64_000


def changed_since(
    folders: Iterable[str],
    since: float,
    refuses: Callable[[str], bool] = lambda path: False,
) -> list[dict[str, Any]]:
    """One row per folder that is there and may be read (requires blocking).

    ``branches`` has name, number of steps and the newest one's words, latest first;
    ``files`` the newest written ones as time and name, ``more`` how many others. Left
    out are what git ignores and KT's own files. ``whole`` is false for a folder that
    was not read to its end. A file counts for the innermost of the folders.
    """
    judge = judge_for(private_closed=True)

    def closed(path: Path) -> bool:
        return bool(judge(path, "read")) or refuses(str(path))

    roots = [one for one in map(Path, folders) if _is_there(one) and not closed(one)]
    until, rows, repos = time.monotonic() + ALL_S, [], set()
    for root in roots:
        inner = [one for one in roots if root in one.parents]
        end = min(until, time.monotonic() + LONGEST_S)
        files, whole = _files(root, inner, since, end, closed)
        rows.append(
            {
                "path": str(root),
                "branches": _branches(root, since, repos),
                "files": files[:FILES_TOLD],
                "more": len(files[FILES_TOLD:]),
                "whole": whole,
            }
        )
    return rows


def _is_there(folder: Path) -> bool:
    try:
        return folder.is_dir()
    except OSError:
        return False


def _files(
    root: Path,
    inner: list[Path],
    since: float,
    until: float,
    closed: Callable[[Path], bool],
) -> tuple[list[tuple[float, str]], bool]:
    home = Path.home()
    if root == home or root in home.parents:
        return [], False
    found, watch = [], Watch(until=until)
    try:
        for path, stat in iter_matching_files_stat(root, "**/*", watch=watch):
            if watch.over():
                break
            if stat is None or stat.st_mtime < since:
                continue
            if any(one in path.parents for one in inner) or closed(path):
                continue
            found.append((stat.st_mtime, path.relative_to(root).as_posix()))
    except OSError as exc:
        logger.info("A folder was not read", folder=str(root), error=str(exc))
        return sorted(found, reverse=True), False
    return sorted(found, reverse=True), not watch.cut


def _branches(root: Path, since: float, told: set[Path]) -> list[tuple[str, int, str]]:
    """What the logs of the branches say; a repository in ``told`` is not told again."""
    try:
        repo = find_repo(root)
        if repo is None or repo.common_dir in told:
            return []
        told.add(repo.common_dir)
        heads = repo.common_dir / "logs" / "refs" / "heads"
        found = []
        for log in heads.rglob("*"):
            if log.is_file() and log.stat().st_mtime >= since:
                if steps := list(_steps(log, since)):
                    name = log.relative_to(heads).as_posix()
                    found.append((steps[-1][0], name, len(steps), steps[-1][1]))
    except (OSError, ValueError, GitViewError) as exc:
        logger.info("A repository was not read", folder=str(root), error=str(exc))
        return []
    return [one[1:] for one in sorted(found, reverse=True)[:BRANCHES_TOLD]]


def _steps(log: Path, since: float) -> Iterator[tuple[float, str]]:
    """When a branch moved after ``since`` and by what, oldest first."""
    with log.open("rb") as file:
        file.seek(max(0, log.stat().st_size - _LOG_BYTES))
        lines = file.read().decode("utf-8", "replace").splitlines()
    for line in lines:
        head, _, words = line.partition("\t")
        at = head.rsplit(" ", 2)[-2:]
        if len(at) == 2 and at[0].isdigit() and int(at[0]) >= int(since):
            yield float(at[0]), words.removeprefix("commit: ")


__all__ = ["changed_since"]
