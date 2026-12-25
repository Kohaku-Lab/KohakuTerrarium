"""``studio/gems/host/traces.py``: a wake whose commands changed something is told so."""

import os
import subprocess
import time
from pathlib import Path

import pytest

from kohakuterrarium.studio.gems.host.traces import left_behind


def _git(folder: Path, *args: str) -> None:
    who = ["-c", "user.name=u", "-c", "user.email=u@x"]
    # Git would tidy up in the background, whose files come and go.
    alone = ["-c", "maintenance.auto=false", "-c", "gc.auto=0"]
    command = ["git", "-C", str(folder), *who, *alone, *args]
    subprocess.run(command, check=True, capture_output=True)


@pytest.fixture
def shop(tmp_path):
    """A repository in which nothing happened for an hour."""
    folder = tmp_path / "my shop"
    folder.mkdir()
    _git(folder, "init")
    (folder / "a.py").write_text("a = 1\n", encoding="utf-8")
    _git(folder, "add", "-A")
    _git(folder, "commit", "-m", "start")
    (folder / "draft.txt").write_text("of the user", encoding="utf-8")
    past = time.time() - 3600
    for at, _folders, names in os.walk(folder):
        for name in names:
            os.utime(Path(at, name), (past, past))
    return folder


def _nothing(_shop: Path) -> None: ...


def _commit_elsewhere(shop: Path) -> None:
    tree = shop.parent / "tree"
    _git(shop, "worktree", "add", "-b", "gem/ruby", str(tree))
    (tree / "b.py").write_text("b = 1\n", encoding="utf-8")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-m", "an idea")


def _branch(shop: Path) -> None:
    _git(shop, "branch", "gem/ruby")


def _edit(shop: Path) -> None:
    (shop / "a.py").write_text("a = 2\n", encoding="utf-8")


def _new_file(shop: Path) -> None:
    (shop / "new.txt").write_text("x", encoding="utf-8")


def _delete(shop: Path) -> None:
    (shop / "a.py").unlink()


@pytest.mark.parametrize(
    ("deed", "changed"),
    [
        (_nothing, False),
        (_commit_elsewhere, True),
        (_branch, True),
        (_edit, True),
        (_new_file, True),
        (_delete, True),
    ],
)
def test_what_a_command_left_is_seen(shop, deed, changed):
    since = time.time() - 60
    deed(shop)
    _git(shop, "status", "--short")
    assert left_behind([f'git -C "{shop}" status'], [], since) is changed
    assert left_behind(["git status"], [str(shop)], since) is changed


def test_where_no_repository_is_known_nobody_can_say_it_was_nothing(tmp_path):
    assert left_behind([f"ls {tmp_path}"], [str(tmp_path / "gone")], time.time())


@pytest.mark.skipif(os.name != "nt", reason="the drives of Git Bash")
def test_a_path_of_git_bash_is_found(shop):
    drive, rest = shop.drive[0].lower(), shop.as_posix()[2:]
    assert not left_behind([f"cd '/{drive}{rest}' && git log"], [], time.time() - 60)
