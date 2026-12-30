"""No test makes a branch or a worktree in the repository of this checkout.

A creature whose working folder is the checkout, or a Git command there, would leave them
to whoever runs the tests. They are read from the files of Git once before the first test
and once after the last. Others work in the same repository meanwhile, each in a worktree
of its own: so what counts are worktrees in the folders of this run, and in CI any branch.
"""

import os
from contextlib import suppress
from pathlib import Path

import pytest

from kohakuterrarium.utils.gitview.repo import repo_at

_ROOT = Path(__file__).resolve().parents[3]


def install(config: pytest.Config) -> None:
    """Watch the repository in the process that sees the whole run."""
    if hasattr(config, "workerinput"):
        return
    if (repo := repo_at(_ROOT)) is not None:
        config.pluginmanager.register(Guard(repo.common_dir), "kt-checkout")


def worktrees(common: Path) -> dict[str, Path]:
    """The folder of each linked worktree of a repository, by the name Git has for it."""
    found = {}
    for one in (common / "worktrees").glob("*/gitdir"):
        # Somebody else may take theirs away just now.
        with suppress(OSError):
            found[one.parent.name] = Path(one.read_text("utf-8").strip()).parent
    return found


def branches(common: Path) -> set[str]:
    """The names of the branches of a repository."""
    heads, packed = common / "refs/heads", common / "packed-refs"
    names = {
        one.relative_to(heads).as_posix() for one in heads.rglob("*") if one.is_file()
    }
    rows = packed.read_text("utf-8").splitlines() if packed.is_file() else []
    refs = (row.partition(" ")[2] for row in rows)
    mark = "refs/heads/"
    return names | {ref.removeprefix(mark) for ref in refs if ref.startswith(mark)}


class Guard:
    """Knows what was in the repository ``common`` when it was made."""

    def __init__(self, common: Path) -> None:
        self._common = common
        self._trees, self._branches = worktrees(common), branches(common)

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        own = session.config._tmp_path_factory.getbasetemp()
        came = self.left_by(own, every_branch=bool(os.environ.get("CI")))
        if not came:
            return
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            told = [
                "tests left this in the repository of the checkout; give the creature "
                "or the command a working folder of its own:",
                *came,
            ]
            reporter.write_line("\n".join(told), red=True)
        session.exitstatus = pytest.ExitCode.TESTS_FAILED

    def left_by(self, run: Path, *, every_branch: bool) -> list[str]:
        """The new worktrees below the folder ``run``, and the new branches if asked."""
        run = run.resolve()
        came = [
            f"worktree {name}: {folder}"
            for name, folder in sorted(worktrees(self._common).items())
            if name not in self._trees and folder.resolve().is_relative_to(run)
        ]
        if every_branch:
            new = branches(self._common) - self._branches
            came += [f"branch {name}" for name in sorted(new)]
        return came
