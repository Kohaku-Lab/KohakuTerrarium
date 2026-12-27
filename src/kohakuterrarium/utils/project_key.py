"""Name the project a folder belongs to, the same from every worktree of it."""

import hashlib
import os
import re
from pathlib import Path

from kohakuterrarium.utils.config_dir import stands_for_place
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.moved import first_at, spelled

git = deferred_module("kohakuterrarium.utils.gitview.process")
find_repo = deferred("kohakuterrarium.utils.gitview.repo:find_repo")


_HASH_LENGTH = 10
_NAME_LENGTH = 40
_UNSAFE = re.compile(r"[^\w.-]+")


def project_key(path: str | Path) -> str:
    """``<folder name>-<hash>`` of the project that contains ``path`` (blocking).

    The project is the main checkout of the Git repository around ``path``, so
    its subfolders and linked worktrees share one key. Outside a repository it
    is the folder itself. The key can be used as a folder name, and stays the same
    when the project went to another computer together with KT.
    """
    return key_of(project_root(path))


def key_of(root: Path) -> str:
    """The key of the project whose folder is ``root``."""
    root = first_at(str(root))
    digest = hashlib.sha256(spelled(root).encode("utf-8", "surrogatepass"))
    name = _UNSAFE.sub("-", root.name).strip("-.")[:_NAME_LENGTH] or "root"
    return f"{name}-{digest.hexdigest()[:_HASH_LENGTH]}"


def project_root(path: str | Path) -> Path:
    """The main checkout around ``path``, a bare repository, or ``path`` (blocking)."""
    folder = Path(os.path.realpath(path))
    if stands_for_place(folder):
        return folder
    try:
        repo = find_repo(folder)
    except (git.GitViewError, OSError):
        return folder
    if repo is None:
        return folder
    if not repo.is_linked:
        return repo.root
    common = Path(os.path.realpath(repo.common_dir))
    return common.parent if common.name == ".git" else common


__all__ = ["key_of", "project_key", "project_root"]
