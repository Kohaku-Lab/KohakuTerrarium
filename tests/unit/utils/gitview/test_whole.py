"""Unit tests for ``whole_diff``: the patch a person decides on is all of a branch."""

import pytest

from kohakuterrarium.utils.gitview import whole_diff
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


@pytest.mark.parametrize("name", ["nope", "--output=stolen", "main;x", "../HEAD"])
def test_a_name_that_is_no_commit_is_refused(tree, name):
    with pytest.raises(GitViewError):
        whole_diff(str(tree.root), name)
    assert not list(tree.root.parent.rglob("stolen"))
