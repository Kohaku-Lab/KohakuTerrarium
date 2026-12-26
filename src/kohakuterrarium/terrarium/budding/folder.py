"""A bud's own copy of a Git project: a worktree on a branch of its own (blocking)."""

import os
import shutil
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.creature_ids import _clean_creature_name, next_free
from kohakuterrarium.utils.gitview.process import Deadline, GitViewError, run_git
from kohakuterrarium.utils.gitview.repo import Repo, find_repo
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.project_key import project_key

logger = get_logger(__name__)

BRANCHES = "kt/"
_TIME_S = 600
_OUTPUT = 64 * 1024 * 1024
# New files of the original that Git does not know yet are copied up to this size.
_NEW_FILES = 200 * 1024 * 1024


@dataclass(frozen=True)
class OwnFolder:
    """Where a bud works, and what stood there when it began.

    ``folder`` is its working folder inside the worktree ``root``; ``source`` is the
    working tree of the original. ``carried`` counts the files taken over that were not
    committed, ``left`` those that were too large.
    """

    folder: str
    root: str
    source: str
    branch: str
    commit: str
    tree: str
    carried: int = 0
    left: int = 0

    def record(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def stands_for(self) -> str:
        """The folder of the original that ``folder`` is the copy of."""
        inside = os.path.relpath(self.folder, self.root)
        return os.path.normpath(os.path.join(self.source, inside))


class _Git:
    """Runs Git with the settings of the user, in one working tree after another."""

    def __init__(self, scratch: Path) -> None:
        self._scratch, self._deadline = scratch, Deadline(_TIME_S)
        self._env = {
            key: value
            for key, value in os.environ.items()
            if not key.upper().startswith("GIT_")
        } | {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}

    def __call__(self, tree: Path | str, *args: str, index: Path | None = None) -> str:
        env = {**self._env, "GIT_INDEX_FILE": str(index)} if index else self._env
        done = run_git(
            ["-C", str(tree), *args],
            cwd=self._scratch,
            env=env,
            deadline=self._deadline,
            limit=_OUTPUT,
        )
        if done.truncated:
            raise GitViewError("too_large")
        return os.fsdecode(done.data)

    def names(self, tree: Path, *args: str) -> list[str]:
        """The paths of a list that ends each with a zero byte."""
        return [name for name in self(tree, *args).split("\0") if name]

    def state(self, tree: Path) -> tuple[str, str]:
        """The commit of a working tree, and what its files are as one hash."""
        own = Path(self(tree, "rev-parse", "--absolute-git-dir").strip()) / "index"
        index = self._scratch / "index"
        if own.exists():
            shutil.copy2(own, index)
        self(tree, "add", "-A", index=index)
        files = self(tree, "write-tree", index=index).strip()
        return self(tree, "rev-parse", "HEAD").strip(), files


def _scratch() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="kt-bud-", ignore_cleanup_errors=True)


def _repo_of(working_dir: str) -> Repo | None:
    try:
        return find_repo(Path(working_dir))
    except (GitViewError, OSError):
        return None


def why_not(working_dir: str) -> str:
    """Why a bud cannot get a copy of its own of ``working_dir``; empty when it can.

    One of ``not_a_repository``, ``no_git`` and ``no_commit``.
    """
    repo = _repo_of(working_dir)
    if repo is None:
        return "not_a_repository"
    with _scratch() as scratch:
        try:
            _Git(Path(scratch))(repo.root, "rev-parse", "--verify", "-q", "HEAD")
        except GitViewError as exc:
            return "no_git" if exc.reason == "no_git" else "no_commit"
    return ""


def make_own(working_dir: str, place: Path, name: str) -> OwnFolder:
    """Make the copy below ``place`` for the bud ``name``, with what is not committed.

    Raises :class:`InvalidRequestError` with what Git said; nothing is left behind then.
    """
    repo = _repo_of(working_dir)
    if repo is None:
        raise InvalidRequestError(f"{working_dir} is not in a Git project")
    with _scratch() as scratch:
        git = _Git(Path(scratch))
        base = place / project_key(repo.root)
        try:
            listed = git(
                repo.root, "for-each-ref", "--format=%(refname:short)", "refs/heads"
            )
            taken = set(listed.splitlines())
            taken |= {f"{BRANCHES}{one.name}" for one in base.glob("*")}
            wanted = _clean_creature_name(name).strip("_-") or "bud"
            branch = next_free(f"{BRANCHES}{wanted}", taken)
            root = base / branch.removeprefix(BRANCHES)
            base.mkdir(parents=True, exist_ok=True)
            commit = git(repo.root, "rev-parse", "HEAD").strip()
            made = ("worktree", "add", "-b", branch, str(root), commit)
            git(repo.root, *made)
            try:
                carried, left = _carry(git, repo.root, root)
                _, files = git.state(root)
            except BaseException:
                _remove(git, repo.root, root, branch)
                raise
        except (GitViewError, OSError) as exc:
            raise InvalidRequestError(f"Git could not make a copy: {exc}") from exc
    inside = Path(working_dir).relative_to(repo.root)
    folder = root / inside
    folder.mkdir(parents=True, exist_ok=True)
    return OwnFolder(
        str(folder), str(root), str(repo.root), branch, commit, files, carried, left
    )


def _carry(git: _Git, source: Path, root: Path) -> tuple[int, int]:
    """Bring what is changed or new in ``source`` into ``root``, not committed there."""
    changed = git.names(source, "diff", "--name-only", "-z", "--no-renames", "HEAD")
    new = git.names(source, "ls-files", "-o", "--exclude-standard", "-z")
    room, carried, left = _NEW_FILES, 0, 0
    for number, name in enumerate([*changed, *new]):
        there, here = source / name, root / name
        if there.is_symlink() or there.is_file():
            size = there.lstat().st_size
            if number >= len(changed):
                if size > room:
                    left += 1
                    continue
                room -= size
            here.parent.mkdir(parents=True, exist_ok=True)
            here.unlink(missing_ok=True)
            shutil.copy2(there, here, follow_symlinks=False)
        elif not there.exists() and here.is_file():
            here.unlink()
        else:
            continue
        carried += 1
    return carried, left


def tidy(own: OwnFolder) -> bool:
    """Remove the copy when nothing in it would be lost; whether it is gone.

    That is when the bud changed nothing, or all it changed is committed and in the
    branch of the original.
    """
    source, root = Path(own.source), Path(own.root)
    if not root.exists():
        return True
    with _scratch() as scratch:
        git = _Git(Path(scratch))
        try:
            commit, files = git.state(root)
            if (commit, files) != (own.commit, own.tree):
                diff = ("diff-tree", "-r", "--name-only", "-z")
                open_here = git.names(root, *diff, "HEAD^{tree}", files)
                if set(open_here) & set(git.names(root, *diff, own.tree, files)):
                    return False
                git(source, "merge-base", "--is-ancestor", commit, "HEAD")
            if git.names(root, "ls-files", "-oi", "--exclude-standard", "-z"):
                # Git ignores them, and nobody else has them.
                return False
            return _remove(git, source, root, own.branch)
        except (GitViewError, OSError) as exc:
            logger.debug("The copy of a bud stays", folder=own.root, reason=str(exc))
            return False


def _remove(git: _Git, source: Path, root: Path, branch: str) -> bool:
    try:
        git(source, "worktree", "remove", "--force", str(root))
        git(source, "branch", "-D", branch)
    except (GitViewError, OSError) as exc:
        logger.warning("The copy of a bud was not removed", error=str(exc))
        return False
    return True


__all__ = ["OwnFolder", "make_own", "tidy", "why_not"]
