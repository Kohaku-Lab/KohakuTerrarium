"""Git in the working trees of buds and their originals (blocking)."""

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.utils.gitview.process import Deadline, GitViewError, run_git

_TIME_S = 600
_OUTPUT = 64 * 1024 * 1024
# Every file counts, whatever part of the project the user has checked out.
_WHOLE = ("-c", "core.sparseCheckout=false", "-c", "core.fsmonitor=false")


@dataclass(frozen=True)
class State:
    """A working tree: its commit, and what is ``staged`` and in its ``files``, each as
    the hash of a tree."""

    commit: str
    staged: str
    files: str


class Git:
    """Runs Git with the settings of the user, in one working tree after another."""

    def __init__(self, scratch: Path) -> None:
        self._scratch, self._deadline = scratch, Deadline(_TIME_S)
        self._env = {
            key: value
            for key, value in os.environ.items()
            if not key.upper().startswith("GIT_")
        } | {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}

    def __call__(
        self,
        tree: Path | str,
        *args: str,
        index: Path | None = None,
        names: list[str] | None = None,
    ) -> str:
        """What the command prints; ``names`` are its input, each ended by a zero byte."""
        env = {**self._env, "GIT_INDEX_FILE": str(index)} if index else self._env
        done = run_git(
            ["-C", str(tree), *args],
            cwd=self._scratch,
            env=env,
            deadline=self._deadline,
            limit=_OUTPUT,
            stdin=b"".join(os.fsencode(name) + b"\0" for name in names or ()),
        )
        if done.truncated:
            raise GitViewError("too_large")
        return os.fsdecode(done.data)

    def names(self, tree: Path, *args: str, index: Path | None = None) -> list[str]:
        """The paths of a list that ends each with a zero byte."""
        return [name for name in self(tree, *args, index=index).split("\0") if name]

    def state(self, tree: Path) -> State:
        """What is in a working tree, in a copy of its index."""
        own = Path(self(tree, "rev-parse", "--absolute-git-dir").strip()) / "index"
        index = self._scratch / "index"
        if own.exists():
            shutil.copy2(own, index)
        self._unmark(tree, index)
        staged = self(tree, *_WHOLE, "write-tree", index=index).strip()
        self(tree, *_WHOLE, "add", "-A", index=index)
        files = self(tree, *_WHOLE, "write-tree", index=index).strip()
        return State(self(tree, "rev-parse", "HEAD").strip(), staged, files)

    def staged_in(self, common: Path, index: Path) -> str:
        """The hash of the tree in the ``index`` of a worktree that is gone."""
        copy = self._scratch / "lost"
        shutil.copy2(index, copy)
        return self(common, *_WHOLE, "write-tree", index=copy).strip()

    def _unmark(self, tree: Path, index: Path) -> None:
        """Take the marks away by which Git passes over changes of a file.

        A marked file that is not there stays marked: it was never checked out.
        """
        rows = self.names(tree, *_WHOLE, "ls-files", "-v", "-z", index=index)
        marked = [row[2:] for row in rows if row[0] == "S" or row[0].islower()]
        if there := [name for name in marked if os.path.lexists(tree / name)]:
            for mark in ("--no-assume-unchanged", "--no-skip-worktree"):
                how = ("update-index", "-z", mark, "--stdin")
                self(tree, *_WHOLE, *how, index=index, names=there)


def scratch_folder() -> tempfile.TemporaryDirectory:
    """A folder for one use of :class:`Git`."""
    return tempfile.TemporaryDirectory(prefix="kt-bud-", ignore_cleanup_errors=True)


__all__ = ["Git", "State", "scratch_folder"]
