"""List what changed in a creature's working tree, and show one file's change."""

import os
import stat
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.utils.gitview.isolated import BIG_FILE, IsolatedGit, isolated_git
from kohakuterrarium.utils.gitview.patch import Change, parse_changes, parse_patch
from kohakuterrarium.utils.gitview.process import Deadline, GitOutput, GitViewError
from kohakuterrarium.utils.gitview.related import (
    related_repos,
    repos_below,
    worktrees,
)
from kohakuterrarium.utils.gitview.repo import Repo, find_repo, repo_at
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TIME_LIMIT = 15.0
MAX_FILES = 2000
MAX_CONTEXT = 100_000
MAX_LINES = 5000
MAX_TEXT = 2 * 1024 * 1024
_LIST_BYTES = 16 * 1024 * 1024
_PATCH_BYTES = 16 * 1024 * 1024
_DIFF = ("--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty", "-M")


def _text(path: bytes) -> tuple[str, bool]:
    """Return a path for display, and whether it can be sent back unchanged."""
    try:
        return path.decode("utf-8"), True
    except UnicodeDecodeError:
        return path.decode("utf-8", "backslashreplace"), False


def _folder(working_dir: str) -> Path:
    folder = Path(working_dir).resolve() if working_dir else None
    if folder is None or not folder.is_dir():
        raise GitViewError("no_working_dir")
    return folder


def _pick_repo(folder: Path, root: str | None) -> Repo | None:
    """Return the repository to report on, refusing one unrelated to ``folder``."""
    home = find_repo(folder)
    if not root:
        return home
    if "\0" in root or not Path(root).is_absolute():
        raise InvalidRequestError("root must be an absolute path")
    for repo in [home, *worktrees(home)] if home else []:
        if os.path.normcase(repo.root) == os.path.normcase(root):
            return repo
    wanted = Path(root).resolve() if _is_below(Path(root), folder, home) else None
    if wanted is None or not _is_below(wanted, folder, home):
        raise InvalidRequestError("root is not part of this creature's workspace")
    repo = repo_at(wanted)
    if repo is None:
        raise InvalidRequestError(f"not a repository: {root}")
    return repo


def _is_below(path: Path, folder: Path, home: Repo | None) -> bool:
    return any(
        path.is_relative_to(top) for top in (folder, home.root if home else folder)
    )


def _index_entry(git: IsolatedGit, path: bytes) -> bytes | None:
    """Return an index line for a file on disk, or None for anything else."""
    try:
        info = os.lstat(os.path.join(os.fsencode(git.repo.root), path))
    except (OSError, ValueError):
        return None
    if stat.S_ISLNK(info.st_mode):
        mode = "120000"
    elif stat.S_ISREG(info.st_mode):
        mode = "100755" if os.name != "nt" and info.st_mode & 0o100 else "100644"
    else:
        return None
    return f"{mode} {git.empty_blob}\t".encode() + path + b"\0"


def _is_big(root: Path, path: bytes) -> bool:
    try:
        info = os.lstat(os.path.join(os.fsencode(root), path))
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size > BIG_FILE


def _track(git: IsolatedGit, paths: list[bytes]) -> None:
    """Add files to the index copy so that a diff reports them."""
    entries = [e for p in paths if (e := _index_entry(git, p)) is not None]
    if entries:
        git.run(
            "update-index", "-z", "--index-info", limit=65536, stdin=b"".join(entries)
        )


def _drop_special(git: IsolatedGit) -> bool:
    """Take pipes and devices out of the index copy; return whether there were any."""
    listed = git.run("ls-files", "-z", "--cached", limit=_LIST_BYTES)
    root = os.fsencode(git.repo.root)
    special = []
    for name in listed.data.split(b"\0")[:-1]:
        try:
            mode = os.lstat(os.path.join(root, name)).st_mode
        except (OSError, ValueError):
            continue
        if not (stat.S_ISREG(mode) or stat.S_ISLNK(mode) or stat.S_ISDIR(mode)):
            special.append(name + b"\0")
    if special:
        git.run(
            "update-index", "--force-remove", "-z", "--stdin", limit=65536,
            stdin=b"".join(special),
        )  # fmt: skip
    return bool(special)


def _raw_diff(git: IsolatedGit, *paths: str) -> GitOutput:
    """List changes; a pipe or device in a file's place counts as its deletion."""
    args = ["diff", git.base, "--raw", "--numstat", "-z", "--abbrev=64", *_DIFF]
    args += ["--", *paths]
    try:
        return git.run(*args, limit=_LIST_BYTES)
    except GitViewError as exc:
        if exc.reason != "failed" or not _drop_special(git):
            raise
    return git.run(*args, limit=_LIST_BYTES)


def _conflicts(git: IsolatedGit, *names: str) -> set[bytes]:
    """Return the paths with an unfinished merge; read it before ``_track``."""
    listed = git.run("ls-files", "-z", "--unmerged", "--", *names, limit=_LIST_BYTES)
    return {
        entry.partition(b"\t")[2] for entry in listed.data.split(b"\0")[:-1] if entry
    }


def _describe(change: Change) -> dict[str, Any]:
    path, exact = _text(change.path)
    row: dict[str, Any] = {
        "path": path,
        "status": change.status,
        "kind": change.kind,
        "added": change.added,
        "removed": change.removed,
        "binary": change.binary,
    }
    if change.old_path is not None:
        row["old_path"], old_exact = _text(change.old_path)
        exact = exact and old_exact
    if change.mode_changed:
        row["mode_changed"] = True
    if not exact:
        row["readable"] = False
    return row


def _collect(git: IsolatedGit) -> tuple[list[Change], list[str], bool]:
    """Return the changed files, the nested repositories and whether some are missing."""
    listed = git.run(
        "ls-files", "-z", "--others", "--exclude-standard", limit=_LIST_BYTES
    )
    names = listed.data.split(b"\0")[:-1]
    nested = [os.fsdecode(n.rstrip(b"/")) for n in names if n.endswith(b"/")]
    files = [n for n in names if not n.endswith(b"/")]
    truncated = listed.truncated or len(files) > MAX_FILES
    files = files[:MAX_FILES]
    conflicts = _conflicts(git)
    big = [n for n in files if _is_big(git.repo.root, n)]
    _track(git, [n for n in files if n not in set(big)])
    diff = _raw_diff(git)
    changes = parse_changes(diff.data)
    changes += [Change(n, "added", binary=True) for n in big]
    for change in changes:
        if change.path in conflicts:
            change.status = "conflicted"
    changes.sort(key=lambda c: c.path)
    truncated = truncated or diff.truncated or len(changes) > MAX_FILES
    return changes[:MAX_FILES], nested, truncated


def _nothing(folder: Path, repo: Repo | None, reason: str) -> dict[str, Any]:
    return {
        "working_dir": str(folder),
        "root": str(repo.root) if repo else None,
        "base": None,
        "reason": reason,
        "files": [],
        "truncated": False,
        "repos": repos_below(folder) if reason == "not_a_repository" else [],
    }


def list_changes(working_dir: str, root: str | None = None) -> dict[str, Any]:
    """Compare a working tree with its last commit.

    ``root`` selects one of the ``repos`` an earlier answer listed. ``base`` is
    None, with a ``reason``, when there is nothing to compare with.
    """
    folder = Path(working_dir)
    repo: Repo | None = None
    try:
        folder = _folder(working_dir)
        repo = _pick_repo(folder, root)
        if repo is None:
            return _nothing(folder, None, "not_a_repository")
        with isolated_git(repo, Deadline(TIME_LIMIT)) as git:
            changes, nested, truncated = _collect(git)
            head = git.head
    except GitViewError as exc:
        logger.info("changes unavailable", reason=exc.reason, error=str(exc))
        return _nothing(folder, repo, exc.reason)
    return {
        "working_dir": str(folder),
        "root": str(repo.root),
        "base": {"commit": head.oid, "branch": head.branch},
        "reason": None,
        "files": [_describe(change) for change in changes],
        "truncated": truncated,
        "repos": related_repos(repo, nested),
    }


def _relative(path: str) -> bytes:
    """Check a path sent by a client and return it the way Git spells it."""
    clean = path.replace("\\", "/") if os.name == "nt" else path
    parts = clean.split("/")
    if (
        not clean
        or "\0" in clean
        or clean.startswith("/")
        or os.path.splitdrive(clean)[0]
        or any(part in ("", ".", "..") for part in parts)
        or any(part.lower() == ".git" for part in parts)
    ):
        raise InvalidRequestError(f"invalid path: {path!r}")
    try:
        return clean.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise InvalidRequestError(f"invalid path: {path!r}") from exc


def file_diff(
    working_dir: str,
    path: str,
    *,
    old_path: str | None = None,
    root: str | None = None,
    context: int = 3,
) -> dict[str, Any]:
    """Return the hunks that turn a file's last commit into what is on disk.

    ``path`` is relative to the repository; ``old_path`` is a renamed file's
    earlier name. ``context`` is the number of unchanged lines around a change.
    """
    wanted = [_relative(path)] + ([_relative(old_path)] if old_path else [])
    context = max(0, min(context, MAX_CONTEXT))
    answer: dict[str, Any] = {
        "path": path,
        "root": None,
        "reason": None,
        "status": None,
        "binary": False,
        "truncated": False,
        "hunks": [],
    }
    try:
        repo = _pick_repo(_folder(working_dir), root)
        if repo is None:
            return answer | {"reason": "not_a_repository"}
        answer["root"] = str(repo.root)
        if _is_big(repo.root, wanted[0]):
            return answer | {"reason": "too_large", "binary": True}
        with isolated_git(repo, Deadline(TIME_LIMIT)) as git:
            return answer | _patch(git, wanted, context)
    except GitViewError as exc:
        logger.info("diff unavailable", reason=exc.reason, error=str(exc))
        return answer | {"reason": exc.reason}


def _patch(git: IsolatedGit, wanted: list[bytes], context: int) -> dict[str, Any]:
    names = [":(literal)" + os.fsdecode(name) for name in wanted]
    conflicts = _conflicts(git, names[0])
    _track(git, wanted[:1])
    changes = parse_changes(_raw_diff(git, *names).data)
    change = next((c for c in changes if c.path == wanted[0]), None)
    if change is None:
        return {}
    if change.path in conflicts:
        change.status = "conflicted"
    if len(changes) > 1:
        # A folder took the file's place or the other way round: leave out its files.
        names += [f":(exclude,literal){os.fsdecode(name)}/" for name in wanted]
    printed = git.run(
        "diff", git.base, "--patch", f"--unified={context}", "--no-color",
        "--submodule=short", *_DIFF, "--", *names, limit=_PATCH_BYTES,
    )  # fmt: skip
    patch = parse_patch(printed.data, MAX_LINES, MAX_TEXT)
    return _describe(change) | {
        "binary": change.binary or patch.binary,
        "hunks": patch.hunks,
        "truncated": patch.truncated or printed.truncated,
    }
