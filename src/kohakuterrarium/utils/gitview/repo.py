"""Find the Git repository a folder belongs to by reading files only."""

import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.utils.gitview.process import GitViewError

_POINTER_LIMIT = 8 * 1024
_ALTERNATES_LIMIT = 64 * 1024
_ALTERNATES_DEPTH = 5
# The long spelling of a local drive, such as ``//?/C:``, is not a network path.
_LONG_LOCAL = re.compile(r"\\\\\?\\[a-z]:")


@dataclass(frozen=True)
class Repo:
    """A working tree and the folders that hold its Git data.

    ``git_dir`` differs from ``common_dir`` for a linked worktree.
    """

    root: Path
    git_dir: Path
    common_dir: Path

    @property
    def is_linked(self) -> bool:
        return self.git_dir != self.common_dir


def read_small(path: Path, limit: int) -> bytes | None:
    """Return a regular file's bytes, or None when absent, special or too large."""
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
    except OSError:
        return None
    return None if len(data) > limit else data


def _share(path: str) -> str:
    """Return the network share of a Windows path, or an empty string."""
    if sys.platform != "win32":
        return ""
    drive = os.path.splitdrive(path.replace("/", "\\"))[0].lower()
    if not drive.startswith("\\\\") or _LONG_LOCAL.match(drive):
        return ""
    return drive


def _follow(target: str, base: Path) -> Path:
    """Resolve a path a repository file names, refusing another machine's."""
    if "\0" in target:
        raise GitViewError("unsupported", "invalid path in the repository")
    share = _share(target)
    if share and share != _share(str(base)):
        raise GitViewError("unsupported", "the repository points to another machine")
    return Path(os.path.normpath(base / target))


def _pointer(path: Path, prefix: str = "") -> str | None:
    data = read_small(path, _POINTER_LIMIT)
    if data is None:
        return None
    text = os.fsdecode(data).rstrip("\r\n")
    return text[len(prefix) :].strip() if text.startswith(prefix) else None


def _folder(path: Path) -> Path | None:
    """Return an existing folder, following a link only on this machine."""
    if path.is_symlink():
        path = _follow(os.readlink(path), path.parent)
    return path if path.is_dir() else None


def _git_dir(folder: Path) -> Path | None:
    entry = folder / ".git"
    try:
        mode = entry.lstat().st_mode
    except OSError:
        return None
    if stat.S_ISLNK(mode) or stat.S_ISDIR(mode):
        return _folder(entry)
    target = _pointer(entry, "gitdir:")
    return _follow(target, folder) if target else None


def repo_at(folder: Path) -> Repo | None:
    """Return the repository whose working tree starts exactly at ``folder``."""
    git_dir = _git_dir(folder)
    if git_dir is None or read_small(git_dir / "HEAD", _POINTER_LIMIT) is None:
        return None
    common = _pointer(git_dir / "commondir")
    common_dir = _follow(common, git_dir) if common else git_dir
    if _folder(common_dir / "objects") is None:
        return None
    return Repo(folder, git_dir, common_dir)


def find_repo(start: Path) -> Repo | None:
    """Return the innermost repository that contains ``start``."""
    for folder in (start, *start.parents):
        repo = repo_at(folder)
        if repo is not None:
            return repo
    return None


def check_object_stores(objects: Path, depth: int = 0) -> None:
    """Refuse an object store that borrows from another machine."""
    data = read_small(objects / "info" / "alternates", _ALTERNATES_LIMIT)
    if data is None or depth >= _ALTERNATES_DEPTH:
        return
    for line in os.fsdecode(data).splitlines():
        if not line or line.startswith("#"):
            continue
        # A quoted line escapes backslashes; both readings are checked.
        plain = line.strip('"')
        for reading in {plain, plain.replace("\\\\", "\\")}:
            check_object_stores(_follow(reading, objects), depth + 1)
