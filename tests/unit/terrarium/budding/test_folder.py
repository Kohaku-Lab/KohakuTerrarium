"""The copy of a project that a bud works in goes only when nothing in it would be lost."""

import pytest

from kohakuterrarium.terrarium.budding.folder import (
    GOING,
    clear_going,
    make_own,
    tidy,
    why_not,
)

from tests.helpers.packages.git_tree import Tree


def _nothing(source: Tree, copy: Tree) -> None:
    pass


def _uncommitted(source: Tree, copy: Tree) -> None:
    copy.write("b.txt", "work\n")


def _carried_file_changed(source: Tree, copy: Tree) -> None:
    copy.write("open.txt", "work\n")


def _committed(source: Tree, copy: Tree) -> None:
    copy.commit(**{"b.txt": "work\n"})


def _merged(source: Tree, copy: Tree) -> None:
    copy.write("b.txt", "work\n")
    copy.git("add", "b.txt")
    copy.git("commit", "-q", "-m", "work")
    source.git("merge", "-q", "kt/bee")


def _ignored(source: Tree, copy: Tree) -> None:
    copy.write("made/result.bin", "work\n")


def _only_caches(source: Tree, copy: Tree) -> None:
    copy.write("made/lib/__pycache__/a.pyc", "compiled\n")
    tag = "Signature: 8a477f597d28d172789f06886806bc55\n"
    copy.write("made/.pytest_cache/CACHEDIR.TAG", tag)
    copy.write("made/.pytest_cache/v/ids", "again\n").chmod(0o444)


def _beside_its_branch(source: Tree, copy: Tree) -> None:
    copy.commit(**{"b.txt": "work\n"})
    copy.git("checkout", "-q", "--detach", "main")
    copy.write("open.txt", "not committed\n")


def _own_repository_inside(source: Tree, copy: Tree) -> None:
    inner = Tree(source.root.parent / "inner")
    inner.commit(**{"c.txt": "one\n"})
    copy.git("-c", "protocol.file.allow=always", "submodule", "add", str(inner.root))
    copy.git("commit", "-q", "-m", "inner")
    source.git("merge", "-q", "kt/bee")
    copy.write("inner/c.txt", "work\n")


def _locked(source: Tree, copy: Tree) -> None:
    source.git("worktree", "lock", str(copy.root))


def _bare_prune(source: Tree, copy: Tree) -> None:
    source.git("worktree", "prune")


@pytest.mark.parametrize(
    ("happens", "goes"),
    [
        (_nothing, True),
        (_merged, True),
        (_uncommitted, False),
        (_carried_file_changed, False),
        (_committed, False),
        (_ignored, False),
        (_only_caches, True),
        (_beside_its_branch, False),
        (_own_repository_inside, False),
        (_locked, False),
        (_bare_prune, True),
    ],
)
def test_a_copy_with_work_that_nobody_else_has_stays(tmp_path, happens, goes):
    source = Tree(tmp_path / "project")
    source.commit(**{"a.txt": "one\n", ".gitignore": "made/\n"})
    source.write("open.txt", "not committed\n")
    own = make_own(str(source.root), tmp_path / "buds", "bee")
    copy = object.__new__(Tree)
    copy.root = tmp_path / own.root
    happens(source, copy)

    assert tidy(own) is goes

    assert copy.root.exists() is not goes
    assert ("kt/bee" in source.git("branch")) is not goes
    assert (source.root / "open.txt").read_text() == "not committed\n"


def test_a_removal_that_was_cut_off_is_finished(tmp_path):
    """KT ended between the files and Git: neither the branch nor the files stay."""
    source = Tree(tmp_path / "project")
    source.commit(**{"a.txt": "one\n"})
    place = tmp_path / "buds"
    own = make_own(str(source.root), place, "bee")
    away = place / GOING / "cut"
    away.parent.mkdir()
    (tmp_path / own.root).rename(away)

    clear_going(place)

    assert not away.exists()
    assert source.git("branch", "--format=%(refname:short)") == "main"
    assert len(source.git("worktree", "list").splitlines()) == 1


def test_two_buds_of_one_name_get_a_branch_each(tmp_path):
    source = Tree(tmp_path / "project")
    source.write("sub/a.txt", "one\n")
    assert why_not(str(source.root)) == "no_commit"
    assert why_not(str(tmp_path)) == "not_a_repository"
    source.commit()
    inside = str(source.root / "sub")
    first, second = (make_own(inside, tmp_path / "buds", "bee") for _ in range(2))
    assert first.branch != second.branch
    assert first.folder != second.folder
    for own in (first, second):
        assert (tmp_path / own.folder / "a.txt").read_text() == "one\n"
