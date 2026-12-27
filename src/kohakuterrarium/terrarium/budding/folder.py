"""A bud's own copy of a Git project: a worktree on a branch of its own (blocking)."""

import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.creature_ids import _clean_creature_name, next_free
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.gitview.process import Deadline, GitViewError, run_git
from kohakuterrarium.utils.gitview.repo import Repo, find_repo, read_small, repo_at
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.project_key import project_key

logger = get_logger(__name__)

BRANCHES = "kt/"
_TIME_S = 600
_OUTPUT = 64 * 1024 * 1024
# New files of the original that Git does not know yet are copied up to this size.
_NEW_FILES = 200 * 1024 * 1024
# What stood in a copy at its birth, kept by Git beside the copy and gone with it.
_BIRTH, _BIRTH_MOST = "kt-bud.json", 64 * 1024
# The folder of copies that are being deleted, beside those of the projects.
GOING = ".going"
# How often something in use is tried again, and how long it is waited in between.
_TRIES, _PAUSE_S = 20, 0.1
# What a folder says that holds only what a program can make again (bford.info/cachedir).
_CACHE_TAG = "CACHEDIR.TAG"
_CACHE_SIGN = b"Signature: 8a477f597d28d172789f06886806bc55"
_COMPILED = "__pycache__"
_changing = threading.Lock()
# A removal younger than this is still under way.
_UNDER_WAY_S = 3600
_deleting = ThreadPoolExecutor(1, thread_name_prefix="kt-bud-files")
# The copies that are looked at now; deleting files beside that would hold it up.
_looked_at: set[Path] = set()


@dataclass(frozen=True)
class OwnFolder:
    """Where a bud works, and what stood there when it began.

    ``folder`` is its working folder inside the worktree ``root``; ``source`` is the
    working tree of the original. ``carried`` counts the files taken over that were not
    committed, ``left`` those that were too large. Without a ``tree`` it is not known
    what stood there.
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


def make_own(working_dir: str, place: Path, name: str, session: str = "") -> OwnFolder:
    """Make the copy below ``place`` for the bud ``name``, with what is not committed.

    ``session`` is the file of the session that the bud is in.
    Raises :class:`InvalidRequestError` with what Git said; nothing is left behind then.
    """
    repo = _repo_of(working_dir)
    if repo is None:
        raise InvalidRequestError(f"{working_dir} is not in a Git project")
    inside = Path(working_dir).relative_to(repo.root)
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
                folder = root / inside
                folder.mkdir(parents=True, exist_ok=True)
                there = (str(folder), str(root), str(repo.root))
                own = OwnFolder(*there, branch, commit, files, carried, left)
                birth = own.record() | {"session": session}
                write_json(repo_at(root).git_dir / _BIRTH, birth)
            except BaseException:
                if away := _remove(git, repo.common_dir, root, branch):
                    _delete(away)
                raise
        except (GitViewError, OSError) as exc:
            raise InvalidRequestError(f"Git could not make a copy: {exc}") from exc
    return own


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


def birth_of(root: Path) -> tuple[OwnFolder, str] | None:
    """What stood in the copy ``root`` at its birth, and the session file of its bud.

    None for one that has no record of it.
    """
    try:
        repo = repo_at(root)
        kept = repo and read_small(repo.git_dir / _BIRTH, _BIRTH_MOST)
        said = json.loads(kept) if kept else None
    except (GitViewError, OSError, ValueError):
        return None
    if not isinstance(said, dict):
        return None
    known = {one.name: said[one.name] for one in fields(OwnFolder) if one.name in said}
    try:
        # The copy may have moved with KT.
        own = OwnFolder(**known | {"root": str(root)})
    except TypeError:
        return None
    return own, str(said.get("session") or "")


def guessed(root: Path) -> OwnFolder:
    """A copy of whose birth nothing is known."""
    try:
        repo = repo_at(root)
    except (GitViewError, OSError):
        repo = None
    source = repo.common_dir.parent if repo is not None else root
    branch = f"{BRANCHES}{root.name}"
    return OwnFolder(str(root), str(root), str(source), branch, "", "")


def tidy(own: OwnFolder, *, wait: bool = True) -> bool:
    """Remove the copy when nothing in it would be lost; whether it is gone.

    That is when the bud changed nothing, or all it changed is committed and in the
    branch of the original. A copy that a program uses stays. Without ``wait`` its files
    are deleted afterwards.
    """
    root = Path(own.root)
    if not root.exists():
        return True
    _looked_at.add(root)
    with _scratch() as scratch:
        git = _Git(Path(scratch))
        try:
            repo = repo_at(root)
            if repo is None or not repo.is_linked or not _is_safe(git, own, repo):
                return False
            away = _remove(git, repo.common_dir, root, own.branch)
        except (GitViewError, OSError) as exc:
            logger.debug("The copy of a bud stays", folder=own.root, reason=str(exc))
            # Somebody else may have removed it meanwhile.
            return not root.exists()
        finally:
            _looked_at.discard(root)
    if away is None:
        return not root.exists()
    if wait:
        _delete(away)
    else:
        _deleting.submit(_delete_in_peace, away)
    return True


def _is_safe(git: _Git, own: OwnFolder, repo: Repo) -> bool:
    """Whether nothing is lost with the copy; an error of Git says no as well."""
    root = repo.root
    # The user locked it, or it has repositories of its own.
    if (repo.git_dir / "locked").exists() or (repo.git_dir / "modules").exists():
        return False
    source = Path(own.source)
    if repo_at(source) is None:
        source = repo.common_dir
    commit, files = git.state(root)
    if (commit, files) != (own.commit, own.tree):
        diff = ("diff-tree", "-r", "--name-only", "-z")
        if open_here := git.names(root, *diff, "HEAD^{tree}", files):
            if not own.tree:
                return False
            if set(open_here) & set(git.names(root, *diff, own.tree, files)):
                return False
        git(source, "merge-base", "--is-ancestor", commit, "HEAD")
    tip = _tip(git, root, own.branch)
    if tip not in ("", commit, own.commit):
        # It went on from its branch, whose commits only that branch has.
        git(source, "merge-base", "--is-ancestor", tip, "HEAD")
    # Git ignores them, and nobody else has them.
    ignored = git.names(root, "ls-files", "-oi", "--exclude-standard", "-z")
    return all(_can_be_made_again(root, ignored))


def _tip(git: _Git, tree: Path, branch: str) -> str:
    """The commit of ``branch``, or empty when there is none."""
    ref = f"refs/heads/{branch}"
    return git(tree, "for-each-ref", "--format=%(objectname)", ref).strip()


def _can_be_made_again(root: Path, names: Iterable[str]) -> Iterable[bool]:
    """For each file, whether it is compiled code or in a folder marked as a cache."""
    marked: dict[Path, bool] = {}

    def is_cache(folder: Path) -> bool:
        if folder == root or not folder.is_relative_to(root):
            return False
        if folder not in marked:
            tag = read_small(folder / _CACHE_TAG, _BIRTH_MOST)
            is_marked = folder.name == _COMPILED or (tag or b"").startswith(_CACHE_SIGN)
            marked[folder] = is_marked or is_cache(folder.parent)
        return marked[folder]

    return (is_cache((root / name).parent) for name in names)


def _remove(git: _Git, common: Path, root: Path, branch: str) -> Path | None:
    """Take the copy away from Git; where its files are to be deleted, None when it stays.

    It gets another place first, which fails as a whole while a program uses it. One that is cut off after that
    is finished by :func:`clear_going`.
    """
    away = root.parent.parent / GOING / f"{int(time.time())}-{uuid4().hex}"
    away.parent.mkdir(exist_ok=True)
    try:
        _patiently(lambda: root.rename(away))
    except FileNotFoundError:
        return None
    except OSError as exc:
        logger.info(
            "A program uses the copy of a bud", folder=str(root), error=str(exc)
        )
        return None
    try:
        _forget(git, common, root, branch)
    except (GitViewError, OSError) as exc:
        logger.warning("Git kept the copy of a bud", folder=str(root), error=str(exc))
        _patiently(lambda: away.rename(root))
        return None
    _leave_empty(root.parent)
    return away


def _forget(git: _Git, common: Path, root: Path, branch: str) -> None:
    """Have Git drop the worktree at ``root``, whose files are gone, and its branch."""
    with _changing:
        git(common, "worktree", "remove", "--force", str(root))
        if _tip(git, common, branch):
            try:
                _patiently(lambda: git(common, "branch", "-D", branch))
            except GitViewError as exc:
                logger.warning(
                    "The branch of a bud stays", branch=branch, error=str(exc)
                )


def _patiently(act: Callable[[], Any]) -> None:
    """Do ``act``, waiting a while for who still uses a file or holds a lock of Git."""
    for left in reversed(range(_TRIES)):
        try:
            act()
            return
        except FileNotFoundError:
            raise
        except (GitViewError, OSError):
            if not left:
                raise
            time.sleep(_PAUSE_S)


def _delete_in_peace(folder: Path) -> None:
    while _looked_at:
        time.sleep(_PAUSE_S)
    _delete(folder)


def _delete(folder: Path) -> None:
    """Delete a folder that nothing needs; what cannot go now goes with the next one."""

    def again(remove: Callable[[str], Any], path: str, _error: Any) -> None:
        # Windows deletes no file that is only to be read.
        try:
            os.chmod(path, stat.S_IRWXU)
            remove(path)
        except (OSError, TypeError) as exc:
            logger.debug("Not deleted yet", path=path, error=str(exc))

    how = {"onexc" if sys.version_info >= (3, 12) else "onerror": again}
    shutil.rmtree(folder, **how)


def _leave_empty(folder: Path) -> None:
    try:
        folder.rmdir()
    except OSError:
        return


def clear_going(place: Path) -> None:
    """Finish the removals below ``place`` that were cut off."""
    for away in place.glob(f"{GOING}/*"):
        since = away.name.partition("-")[0]
        if since.isdecimal() and time.time() - int(since) < _UNDER_WAY_S:
            continue
        repo = repo_at(away)
        if repo is not None and repo.is_linked:
            named = os.fsdecode(read_small(repo.git_dir / "gitdir", _BIRTH_MOST))
            was_at = Path(os.path.normpath(repo.git_dir / named.strip())).parent
            born = birth_of(away)
            branch = born[0].branch if born else f"{BRANCHES}{was_at.name}"
            with _scratch() as scratch:
                try:
                    _forget(_Git(Path(scratch)), repo.common_dir, was_at, branch)
                except (GitViewError, OSError) as exc:
                    logger.debug("Git keeps a copy", folder=str(was_at), error=str(exc))
                    continue
        _delete(away)


__all__ = [
    "BRANCHES",
    "GOING",
    "OwnFolder",
    "birth_of",
    "clear_going",
    "guessed",
    "make_own",
    "tidy",
    "why_not",
]
