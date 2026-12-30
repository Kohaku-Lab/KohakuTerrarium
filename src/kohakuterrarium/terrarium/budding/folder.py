"""A bud's own copy of a Git project: a worktree on a branch of its own (blocking)."""

import json
import os
import shutil
import stat
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.creature_ids import _clean_creature_name, next_free
from kohakuterrarium.terrarium.budding.git import Git, scratch_folder
from kohakuterrarium.terrarium.budding.lost import (
    Files,
    files_in,
    is_safe,
    is_spent,
    tip_of,
)
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.gitview.process import GitViewError
from kohakuterrarium.utils.gitview.repo import Repo, find_repo, read_small, repo_at
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.project_key import project_key

logger = get_logger(__name__)

BRANCHES = "kt/"
# New files of the original that Git does not know yet are copied up to this size.
_NEW_FILES = 200 * 1024 * 1024
# What stood in a copy at its birth, kept by Git beside the copy and gone with it.
_BIRTH, _BIRTH_MOST = "kt-bud.json", 64 * 1024
# The folder of copies that are being deleted, beside those of the projects.
GOING = ".going"
# How often something in use is tried again, and how long it is waited in between.
_TRIES, _PAUSE_S = 20, 0.1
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

    def placed_at(self, root: Path) -> "OwnFolder":
        """The same copy where its ``root`` is now, or by another name of it."""
        inside = os.path.relpath(self.folder, self.root)
        folder = os.path.normpath(os.path.join(root, inside))
        return replace(self, folder=folder, root=str(root))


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
    with scratch_folder() as scratch:
        try:
            Git(Path(scratch))(repo.root, "rev-parse", "--verify", "-q", "HEAD")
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
    with scratch_folder() as scratch:
        git = Git(Path(scratch))
        base = place / project_key(repo.root)
        try:
            _forget_lost(git, repo.common_dir, place)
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
                files = git.state(root).files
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


def _carry(git: Git, source: Path, root: Path) -> tuple[int, int]:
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
        said = _birth_in(repo.git_dir) if repo is not None else None
        # The copy may have moved with KT.
        return said and (said[0].placed_at(root), said[1])
    except (GitViewError, OSError, ValueError):
        return None


def _birth_in(git_dir: Path) -> tuple[OwnFolder, str] | None:
    """What Git keeps of the birth of a copy in the folder it has for that worktree."""
    kept = read_small(git_dir / _BIRTH, _BIRTH_MOST)
    said = json.loads(kept) if kept else None
    if not isinstance(said, dict):
        return None
    known = {one.name: said[one.name] for one in fields(OwnFolder) if one.name in said}
    try:
        return OwnFolder(**known), str(said.get("session") or "")
    except TypeError:
        return None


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
    with scratch_folder() as scratch:
        git = Git(Path(scratch))
        try:
            if (whole := _spare(git, own)) is None:
                return False
            repo, before = whole
            away = _remove(git, repo.common_dir, root, own.branch, before)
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


def _spare(git: Git, own: OwnFolder) -> tuple[Repo, Files] | None:
    """The copy and its files when nothing would be lost with it, else None."""
    repo = repo_at(Path(own.root))
    if repo is None or not repo.is_linked:
        return None
    files = files_in(repo.root)
    return (repo, files) if is_safe(git, own, repo, files, _born_at(repo)) else None


def holds_work(own: OwnFolder) -> bool:
    """Whether something would be lost with the copy, or nobody can tell."""
    if not Path(own.root).exists():
        return False
    with scratch_folder() as scratch:
        try:
            return _spare(Git(Path(scratch)), own) is None
        except (GitViewError, OSError) as exc:
            logger.debug(
                "A copy of a bud is not known", folder=own.root, error=str(exc)
            )
            return True


def _born_at(repo: Repo) -> int:
    """When the copy was whole, in nanoseconds; without a record when it was begun."""
    for one in (repo.git_dir / _BIRTH, repo.root / ".git"):
        if one.exists():
            return one.stat().st_mtime_ns
    return 0


def _remove(
    git: Git, common: Path, root: Path, branch: str, before: dict | None = None
) -> Path | None:
    """Take the copy away from Git; where its files are to be deleted, None when it stays.

    It gets another place first, which fails as a whole while a program uses it. With the
    files from ``before`` it was looked at, it comes back when one changed since. One that
    is cut off after that is finished by :func:`clear_going`.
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
        if before is not None and files_in(away) != before:
            raise GitViewError("changed", "a file changed meanwhile")
        _forget(git, common, root, branch)
    except (GitViewError, OSError) as exc:
        logger.info("The copy of a bud came back", folder=str(root), error=str(exc))
        _patiently(lambda: away.rename(root))
        return None
    _leave_empty(root.parent)
    return away


def _forget(git: Git, common: Path, root: Path, branch: str) -> None:
    """Have Git drop the worktree at ``root``, whose files are gone, and its branch."""
    with _changing:
        git(common, "worktree", "remove", "--force", str(root))
        if tip_of(git, common, branch):
            try:
                _patiently(lambda: git(common, "branch", "-D", branch))
            except GitViewError as exc:
                logger.warning(
                    "The branch of a bud stays", branch=branch, error=str(exc)
                )


def _forget_lost(git: Git, common: Path, place: Path) -> None:
    """Have Git drop what it has of copies below ``place`` whose folder is gone, such as
    with the whole folder of KT, and their branches when those hold nothing of their own.
    """
    if any(place.glob(f"{GOING}/*")):
        # One that is being removed has another place meanwhile.
        return
    place = real_path(place)
    for kept in (common / "worktrees").glob(f"*/{_BIRTH}"):
        try:
            born = _birth_in(kept.parent)
            root = born and real_path(born[0].root)
            if not root or not root.is_relative_to(place) or root.exists():
                continue
            if is_spent(git, born[0], common, kept.parent):
                _forget(git, common, Path(born[0].root), born[0].branch)
        except (GitViewError, OSError, ValueError) as exc:
            logger.debug("Git keeps a lost copy", kept=str(kept), error=str(exc))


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
            with scratch_folder() as scratch:
                try:
                    _forget(Git(Path(scratch)), repo.common_dir, was_at, branch)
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
    "holds_work",
    "make_own",
    "tidy",
    "why_not",
]
