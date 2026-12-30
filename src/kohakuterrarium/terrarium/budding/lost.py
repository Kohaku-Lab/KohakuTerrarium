"""Whether anything would be lost with the copy of a bud (blocking)."""

import os
import stat
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.budding.git import Git
from kohakuterrarium.utils.gitview.repo import Repo, read_small, repo_at

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.budding.folder import OwnFolder

# What a folder says that holds only what a program can make again (bford.info/cachedir).
_CACHE_TAG, _CACHE_TAG_MOST = "CACHEDIR.TAG", 64 * 1024
_CACHE_SIGN = b"Signature: 8a477f597d28d172789f06886806bc55"
_COMPILED = "__pycache__"
_REPOSITORY = ".git"
# What Git keeps beside a worktree that is locked, has submodules, or is in the middle of
# a merge, a rebase and the like, with changes put aside for it.
_UNDER_WAY = (
    "locked",
    "modules",
    "MERGE_HEAD",
    "MERGE_AUTOSTASH",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "BISECT_LOG",
    "rebase-merge",
    "rebase-apply",
    "sequencer",
)
_DIFF = ("diff-tree", "-r", "--name-only", "-z")
_GITLINK = "160000 "

Files = dict[str, tuple[int, ...]]


def files_in(root: Path) -> Files:
    """Every file below ``root`` with its size and times; links are not followed.

    A folder that cannot be read raises ``OSError``.
    """
    found: Files = {}
    folders = [("", root)]
    while folders:
        above, folder = folders.pop()
        with os.scandir(folder) as entries:
            for one in entries:
                name, about = f"{above}{one.name}", one.stat(follow_symlinks=False)
                if stat.S_ISDIR(about.st_mode) and not _is_junction(about):
                    folders.append((f"{name}/", Path(one.path)))
                    if one.name.lower() != _REPOSITORY:
                        continue
                times = (about.st_mtime_ns, 0 if os.name == "nt" else about.st_ctime_ns)
                found[name] = (about.st_size, *times)
    return found


def _is_junction(about: os.stat_result) -> bool:
    tag = getattr(about, "st_reparse_tag", 0)
    return tag != 0 and tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)


def is_safe(git: Git, own: "OwnFolder", repo: Repo, there: Files, born: int) -> bool:
    """Whether nothing is lost with the copy; an error of Git says no as well.

    ``there`` are its files, and ``born`` is when it was whole, in nanoseconds.
    """
    root, kept = repo.root, repo.git_dir
    if _is_under_way(kept):
        return False
    source = Path(own.source)
    if repo_at(source) is None:
        source = repo.common_dir
    return (
        not _has_repository(there)
        and _is_in_project(git, own, root, source, there)
        and not _left_commits(git, own, repo, source)
        and not _changed_unseen(git, root, there, born)
        and all(_can_be_made_again(root, _ignored(git, root)))
    )


def is_spent(git: Git, own: "OwnFolder", common: Path, kept: Path) -> bool:
    """Whether nothing is lost with what Git has of a copy whose files are gone.

    ``kept`` is the folder it has for that worktree in the repository ``common``. Its
    commits are in another branch, and nothing was staged that is in none.
    """
    if _is_under_way(kept):
        return False
    head = (kept / "HEAD").read_text("utf-8").strip()
    log = kept / "logs" / "HEAD"
    went = "\tcheckout: " in (log.read_text("utf-8", "replace") if log.exists() else "")
    if went or head != f"ref: refs/heads/{own.branch}":
        return False
    commits = [own.commit]
    if tip := tip_of(git, common, own.branch):
        others = (f"--exclude={own.branch}", "--branches", "--tags", "--remotes")
        if git(common, "rev-list", "--max-count=1", tip, "--not", *others).strip():
            return False
        commits.append(tip)
    if not (kept / "index").exists():
        return True
    trees = [git(common, "rev-parse", f"{one}^{{tree}}").strip() for one in commits]
    return git.staged_in(common, kept / "index") in trees


def _is_under_way(kept: Path) -> bool:
    return any((kept / name).exists() for name in _UNDER_WAY) or any(
        one.is_file() for one in (kept / "refs").rglob("*")
    )


def _has_repository(there: Files) -> bool:
    """Whether another repository is inside, which Git looks into nowhere."""
    return any(name.lower().endswith(f"/{_REPOSITORY}") for name in there)


def _is_in_project(
    git: Git, own: "OwnFolder", root: Path, source: Path, there: Files
) -> bool:
    """Whether its files and commits are as at its birth, or in the branch of the original."""
    now = git.state(root)
    links = [
        row.partition("\t")[2] + "/"
        for row in git.names(root, "ls-tree", "-r", "-z", now.files)
        if row.startswith(_GITLINK)
    ]
    if links and any(name.startswith(tuple(links)) for name in there):
        return False
    if (now.commit, now.files) != (own.commit, own.tree):
        if open_here := git.names(root, *_DIFF, "HEAD^{tree}", now.files):
            if not own.tree:
                return False
            if set(open_here) & set(git.names(root, *_DIFF, own.tree, now.files)):
                return False
        git(source, "merge-base", "--is-ancestor", now.commit, "HEAD")
    if now.staged != now.files:
        # What was staged and is neither committed nor in the files.
        only = git.names(root, *_DIFF, "HEAD^{tree}", now.staged)
        if set(only) & set(git.names(root, *_DIFF, now.files, now.staged)):
            return False
    tip = tip_of(git, root, own.branch)
    if tip not in ("", now.commit, own.commit):
        # It went on from its branch, whose commits only that branch has.
        git(source, "merge-base", "--is-ancestor", tip, "HEAD")
    return True


def tip_of(git: Git, tree: Path, branch: str) -> str:
    """The commit of ``branch``, or empty when there is none."""
    ref = f"refs/heads/{branch}"
    return git(tree, "for-each-ref", "--format=%(objectname)", ref).strip()


def _left_commits(git: Git, own: "OwnFolder", repo: Repo, source: Path) -> bool:
    """Whether the bud went away from commits that no branch has.

    What it reset or amended it gave up itself.
    """
    log = repo.git_dir / "logs" / "HEAD"
    rows = log.read_text("utf-8", "replace").splitlines() if log.exists() else []
    left = {row.split(" ", 1)[0] for row in rows if "\tcheckout: " in row} - {
        own.commit
    }
    if not left:
        return False
    here = git(repo.root, "rev-parse", "HEAD").strip()
    main = git(source, "rev-parse", "HEAD").strip()
    others = (f"--exclude={own.branch}", "--branches", "--tags", "--remotes")
    kept = (here, main, own.commit, *others)
    asked = ("rev-list", "--max-count=1", *sorted(left), "--not", *kept)
    return bool(git(repo.root, *asked).strip())


def _changed_unseen(git: Git, root: Path, there: Files, born: int) -> bool:
    """Whether a file changed that a filter of the user shows to Git in another form, as
    one that leaves out the results of a notebook. That of Git LFS keeps the whole file.
    """
    settings = git.names(root, "config", "--list", "--name-only", "-z")
    drivers = {
        name.removeprefix("filter.").rpartition(".")[0]
        for name in settings
        if name.startswith("filter.") and name.endswith((".clean", ".process"))
    }
    for driver in sorted(drivers - {"lfs"}):
        for name in git.names(root, "ls-files", "-z", "--", f":(attr:filter={driver})"):
            if name in there and there[name][1] > born:
                return True
    return False


def _ignored(git: Git, root: Path) -> list[str]:
    """The files that Git ignores by any rule of the project or the user: nobody else has them."""
    return git.names(root, "ls-files", "-oi", "--exclude-standard", "-z")


def _can_be_made_again(root: Path, names: Iterable[str]) -> Iterable[bool]:
    """For each file, whether it is compiled code or in a folder marked as a cache."""
    marked: dict[Path, bool] = {}

    def is_cache(folder: Path) -> bool:
        if folder == root or not folder.is_relative_to(root):
            return False
        if folder not in marked:
            tag = read_small(folder / _CACHE_TAG, _CACHE_TAG_MOST) or b""
            is_marked = folder.name == _COMPILED or tag.startswith(_CACHE_SIGN)
            marked[folder] = is_marked or is_cache(folder.parent)
        return marked[folder]

    return (is_cache((root / name).parent) for name in names)


__all__ = ["Files", "files_in", "is_safe", "is_spent", "tip_of"]
