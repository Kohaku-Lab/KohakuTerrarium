"""Everything a branch holds that another one does not, as one patch."""

import re

from kohakuterrarium.utils.gitview.changes import (
    _DIFF,
    _LIST_BYTES,
    TIME_LIMIT,
    _folder,
    _track,
)
from kohakuterrarium.utils.gitview.head import named_commit
from kohakuterrarium.utils.gitview.isolated import IsolatedGit, isolated_git
from kohakuterrarium.utils.gitview.process import Deadline, GitViewError
from kohakuterrarium.utils.gitview.repo import find_repo

MAX_PATCH = 16 * 1024 * 1024
_REVISION = re.compile(r"[\w@][\w./@{}~^+-]*")


def whole_diff(working_dir: str, against: str = "", of: str = "") -> tuple[str, bytes]:
    """The branch's name and the patch from where it left ``against`` to now.

    "Now" is the working tree, files Git does not know yet included, or the commit
    ``of``. Without ``against`` it starts at the last commit. The name is "" where no
    branch is checked out. Blocking.
    """
    repo = find_repo(_folder(working_dir))
    if repo is None:
        raise GitViewError("not_a_repository")
    with isolated_git(repo, Deadline(TIME_LIMIT)) as git:
        start = _commit(git, against) if against else git.base
        end = _commit(git, of) if of else ""
        if against and (end or git.head.oid):
            found = git.run("merge-base", start, end or git.base, limit=4096)
            start = found.data.decode().strip()
        if not end:
            _track(git, _unknown(git))
        printed = git.run(
            "diff", start, *([end] if end else []), "--patch", "--no-color",
            "--submodule=short", *_DIFF, limit=MAX_PATCH,
        )  # fmt: skip
        if printed.truncated:
            raise GitViewError("too_large", "the changes are larger than 16 MiB")
        return of or git.head.branch or "", printed.data


def what_became(working_dir: str, against: str, branch: str, patch: bytes) -> str:
    """ "in" when the commit ``against`` holds all of ``patch`` by now, however it got there.

    "gone" when it does not and there is no ``branch`` any more, else "". Without
    ``against`` it is the last commit. Blocking.
    """
    repo = find_repo(_folder(working_dir))
    if repo is None:
        raise GitViewError("not_a_repository")
    with isolated_git(repo, Deadline(TIME_LIMIT)) as git:
        commit = _commit(git, against) if against else git.base
        git.run("read-tree", commit, limit=4096)
        try:
            # What can be taken out of a commit is in it.
            git.run("apply", "--cached", "--check", "-R", "-", limit=4096, stdin=patch)
        except GitViewError as exc:
            if exc.reason != "failed":
                raise
        else:
            return "in"
        # A branch without a commit of its own is known by HEAD alone.
        known = not branch or branch == git.head.branch or named_commit(repo, branch)
    return "" if known else "gone"


def _commit(git: IsolatedGit, name: str) -> str:
    """The commit a branch, tag or revision stands for."""
    if not _REVISION.fullmatch(name):
        raise GitViewError("failed", f"{name!r} is no branch or commit")
    if found := named_commit(git.repo, name):
        name = found
    try:
        out = git.run("rev-parse", "--verify", "-q", f"{name}^{{commit}}", limit=4096)
    except GitViewError as exc:
        if exc.reason != "failed":
            raise
        raise GitViewError("failed", f"there is no branch or commit {name!r}") from exc
    return out.data.decode().strip()


def _unknown(git: IsolatedGit) -> list[bytes]:
    listed = git.run(
        "ls-files", "-z", "--others", "--exclude-standard", limit=_LIST_BYTES
    )
    return [n for n in listed.data.split(b"\0")[:-1] if not n.endswith(b"/")]


__all__ = ["what_became", "whole_diff"]
