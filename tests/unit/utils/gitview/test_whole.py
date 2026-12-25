"""Unit tests for the patch a person decides on: it is all of a branch, and is found again
in the branch it went into, however it got there."""

import os

import pytest

from kohakuterrarium.utils.gitview import what_became, whole_diff
from kohakuterrarium.utils.gitview.process import GitViewError


@pytest.mark.parametrize("packed", [False, True])
def test_the_patch_makes_the_branch_out_of_where_it_left_main(tree, packed):
    tree.git("switch", "-q", "-c", "feat/lamp")
    tree.commit(**{"lamp.txt": "dim\n"})
    tree.write("lamp.txt", "bright\n")
    tree.write("dir/new.txt", "nobody added me\n")
    tree.write(".gitignore", "junk\n")
    tree.write("junk", "x\n")
    # What main got meanwhile is no part of the branch.
    other = tree.root.parent / "other"
    tree.git("worktree", "add", "-q", str(other), "main")
    (other / "keep-out.txt").write_text("main went on\n", encoding="utf-8")
    tree.git("-C", str(other), "add", "-A")
    tree.git("-C", str(other), "commit", "-q", "-m", "on main")
    if packed:
        tree.git("pack-refs", "--all")

    name, patch = whole_diff(str(tree.root), "main")
    assert name == "feat/lamp"
    assert tree.git("status", "--short").splitlines()[-1] == "?? dir/new.txt"

    start = tree.git("merge-base", "main", "HEAD")
    again = tree.root.parent / "again"
    tree.git("worktree", "add", "-q", "--detach", str(again), start)
    (again / "all.patch").write_bytes(patch)
    tree.git("-C", str(again), "apply", "all.patch")
    made = {p.name: p.read_text() for p in again.iterdir() if p.is_file()}
    assert made["lamp.txt"] == "bright\n"
    assert (again / "dir/new.txt").read_text() == "nobody added me\n"
    assert not {"junk", "keep-out.txt"} & made.keys()

    # Two names compare commits, whatever lies about in the folder.
    _, committed = whole_diff(str(tree.root), "main", "feat/lamp")
    assert b"+dim" in committed and b"new.txt" not in committed


def test_a_change_of_the_same_size_in_the_same_moment_is_in_the_patch(tree):
    # Git knows such a file only by reading it, which the time of its index makes it do.
    tree.git("config", "core.trustctime", "false")
    tree.commit(**{"prices.json": "12\n"})
    index = tree.root / ".git/index"
    at = (index.stat().st_mtime_ns // 10**9 - 60) * 10**9
    os.utime(tree.root / "prices.json", ns=(at, at))
    tree.git("update-index", "--refresh")
    tree.write("prices.json", "13\n")
    tree.write("beside.txt", "nobody added me\n")
    for path in (tree.root / "prices.json", index):
        os.utime(path, ns=(at, at))
    _, patch = whole_diff(str(tree.root), "main")
    assert b"+13" in patch and b"beside.txt" in patch


@pytest.mark.parametrize("name", ["nope", "--output=stolen", "main;x", "../HEAD"])
def test_a_name_that_is_no_commit_is_refused(tree, name):
    with pytest.raises(GitViewError):
        whole_diff(str(tree.root), name)
    assert not list(tree.root.parent.rglob("stolen"))


@pytest.mark.parametrize(
    "by_hand, became",
    [
        ([], ""),
        ([("merge", "-q", "--no-ff", "lamp")], "in"),
        ([("merge", "-q", "--squash", "lamp"), ("commit", "-qm", "all")], "in"),
        ([("cherry-pick", "main..lamp"), ("branch", "-D", "lamp")], "in"),
        ([("cherry-pick", "lamp~1")], ""),
        ([("branch", "-D", "lamp")], "gone"),
    ],
)
def test_what_became_of_a_branch(tree, by_hand, became):
    tree.git("switch", "-q", "-c", "lamp")
    tree.commit(**{"lamp.txt": "dim\n"})
    tree.commit(**{"shade.txt": "red\n", "lamp.txt": "bright\n"})
    _, patch = whole_diff(str(tree.root), "main")
    tree.git("switch", "-q", "main")
    tree.commit(**{"other.txt": "main went on\n"})
    # What lies in the folder and is in no commit does not count.
    tree.write("lamp.txt", "bright\n") if not by_hand else None
    for step in by_hand:
        tree.git(*step)
    before = tree.git("status", "--short")
    assert what_became(str(tree.root), "main", "lamp", patch) == became
    assert tree.git("status", "--short") == before


def test_changes_beside_the_last_commit_are_in_once_they_are_committed(tree):
    tree.write("lamp.txt", "bright\n")
    branch, patch = whole_diff(str(tree.root))
    assert what_became(str(tree.root), branch, branch, patch) == ""
    tree.git("add", "-A")
    tree.git("commit", "-qm", "lamp")
    assert what_became(str(tree.root), branch, branch, patch) == "in"
