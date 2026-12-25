"""Whether the commands of a wake left something behind in the repositories they name."""

import os
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

from kohakuterrarium.utils.gitview.changes import list_changes
from kohakuterrarium.utils.gitview.process import GitViewError
from kohakuterrarium.utils.gitview.repo import Repo, find_repo
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_WORD = re.compile(r"\"([^\"]*)\"|'([^']*)'|([^\s;|&<>()\"']+)")
_SHELL_DRIVE = re.compile(r"^/([A-Za-z])(?=/|$)")


def left_behind(commands: Iterable[str], places: Iterable[str], since: float) -> bool:
    """Whether a commit, a branch or a file is newer than ``since`` (requires blocking).

    ``places`` are looked at besides the paths that ``commands`` name. Where no
    repository is found or one cannot be read, nobody knows, and the answer is yes.
    """
    try:
        named = [*map(Path, places), *_paths(commands)]
        repos = {repo.root: repo for repo in map(_repo_of, named) if repo is not None}
        return not repos or any(_is_newer(repo, since) for repo in repos.values())
    except Exception as exc:  # noqa: BLE001 - the diary then shows the wake as it is
        logger.info("What a wake changed is not known", error=str(exc))
        return True


def _paths(commands: Iterable[str]) -> Iterator[Path]:
    """The absolute paths that are words of a command."""
    for command in commands:
        for groups in _WORD.findall(command):
            word = next(filter(None, groups), "")
            if sys.platform == "win32":
                word = _SHELL_DRIVE.sub(r"\1:", word)
            path = Path(word).expanduser() if word.startswith("~") else Path(word)
            if path.is_absolute():
                yield path


def _repo_of(path: Path) -> Repo | None:
    try:
        there = next((one for one in (path, *path.parents) if one.is_dir()), None)
        return find_repo(there) if there is not None else None
    except (OSError, ValueError, GitViewError):
        return None


def _is_newer(repo: Repo, since: float) -> bool:
    heads = repo.common_dir / "logs" / "refs" / "heads"
    logs = [Path(at, name) for at, _, names in os.walk(heads) for name in names]
    if any(_changed_at(log) >= since for log in logs):
        return True
    found = list_changes(str(repo.root), str(repo.root))
    if found["base"] is None:
        return True
    files = [repo.root / one["path"] for one in found["files"]]
    return any(_changed_at(file) >= since for file in files)


def _changed_at(path: Path) -> float:
    """When a file was written, or the folder of one that is gone."""
    for one in (path, *path.parents):
        try:
            return one.stat().st_mtime
        except OSError:
            continue
    return 0.0


__all__ = ["left_behind"]
