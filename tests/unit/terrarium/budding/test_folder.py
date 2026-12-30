"""The copy of a project that a bud works in goes only when nothing in it would be lost."""

import os
import re
import shutil
from pathlib import Path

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


def _repository_cloned_into_it(source: Tree, copy: Tree) -> None:
    inner = Tree(copy.root / "lib")
    inner.commit(**{"c.txt": "one\n"})
    copy.git("add", "lib")
    copy.git("commit", "-q", "-m", "lib")
    source.git("merge", "-q", "kt/bee")
    inner.write("c.txt", "work\n")


def _files_where_a_repository_was(source: Tree, copy: Tree) -> None:
    _repository_cloned_into_it(source, copy)
    shutil.rmtree(copy.root / "lib/.git", onerror=_writable)


def _writable(remove, path, _error) -> None:
    os.chmod(path, 0o700)
    remove(path)


def _repository_in_a_folder_of_the_project(source: Tree, copy: Tree) -> None:
    Tree(copy.root / "sub").git("commit", "-q", "--allow-empty", "-m", "work")


def _assume_unchanged(source: Tree, copy: Tree) -> None:
    copy.git("update-index", "--assume-unchanged", "a.txt")
    copy.write("a.txt", "work\n")


def _skip_worktree(source: Tree, copy: Tree) -> None:
    copy.git("update-index", "--skip-worktree", "a.txt")
    copy.write("a.txt", "work\n")


def _part_of_the_project(source: Tree, copy: Tree) -> None:
    copy.git("sparse-checkout", "set", "other")
    assert not (copy.root / "sub").exists()


def _work_beside_that_part(source: Tree, copy: Tree) -> None:
    _part_of_the_project(source, copy)
    copy.write("sub/s.txt", "work\n")


def _excluded(source: Tree, copy: Tree) -> None:
    (source.root / ".git/info").mkdir(exist_ok=True)
    source.write(".git/info/exclude", "*.log\n")
    copy.write("run.log", "work\n")


def _behind_a_filter(source: Tree, copy: Tree) -> None:
    """As one that takes the results out of a notebook."""
    copy.git("config", "filter.short.clean", "sed /^result/d")
    source.write(".git/info/attributes", "a.txt filter=short\n")
    copy.write("a.txt", "one\nresult: work\n")
    assert not copy.git("diff")


def _staged_only(source: Tree, copy: Tree) -> None:
    copy.write("a.txt", "work\n")
    copy.git("add", "a.txt")
    copy.write("a.txt", "one\n")


def _stash(source: Tree, copy: Tree) -> None:
    copy.write("a.txt", "work\n")
    copy.git("stash", "-q", "--", "a.txt")
    assert source.git("stash", "list")


def _half_a_rebase(source: Tree, copy: Tree) -> None:
    """It holds what was not committed until it is over."""
    source.write("b.txt", "one\n")
    source.git("add", "b.txt")
    source.git("commit", "-q", "-m", "b")
    copy.write("a.txt", "work\n")
    copy.git("config", "sequence.editor", "echo break >")
    copy.git("rebase", "-q", "-i", "--autostash", "main")
    assert (copy.root / "a.txt").read_text() == "one\n"


def _left_a_commit(source: Tree, copy: Tree) -> None:
    copy.git("checkout", "-q", "--detach")
    copy.commit(**{"b.txt": "work\n"})
    copy.git("checkout", "-q", "kt/bee")
    copy.write("open.txt", "not committed\n")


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
        (_repository_cloned_into_it, False),
        (_files_where_a_repository_was, False),
        (_repository_in_a_folder_of_the_project, False),
        (_assume_unchanged, False),
        (_skip_worktree, False),
        (_part_of_the_project, True),
        (_work_beside_that_part, False),
        (_excluded, False),
        (_behind_a_filter, False),
        (_staged_only, False),
        (_stash, True),
        (_half_a_rebase, False),
        (_left_a_commit, False),
    ],
)
def test_a_copy_with_work_that_nobody_else_has_stays(tmp_path, happens, goes):
    source = Tree(tmp_path / "project")
    source.write("sub/s.txt", "one\n")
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


def test_a_file_that_changes_while_the_copy_goes_brings_it_back(tmp_path, monkeypatch):
    source = Tree(tmp_path / "project")
    source.commit(**{"a.txt": "one\n"})
    own = make_own(str(source.root), tmp_path / "buds", "bee")
    root = Path(own.root)
    rename = Path.rename

    def write_then_rename(path: Path, target: Path) -> Path:
        if path == root:
            (path / "a.txt").write_text("work\n")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", write_then_rename)
    assert not tidy(own)
    assert (root / "a.txt").read_text() == "work\n"
    assert "kt/bee" in source.git("branch")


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


@pytest.mark.parametrize(
    ("happened", "goes"),
    [
        (_nothing, True),
        (_uncommitted, True),
        (_merged, True),
        (_committed, False),
        (_staged_only, False),
        (_locked, False),
        (_beside_its_branch, False),
        (_left_a_commit, False),
    ],
)
def test_what_git_has_of_a_copy_that_is_gone_goes_with_the_next_bud(
    tmp_path, happened, goes
):
    """Somebody deleted the folder of KT. A worktree of theirs may be on a disk that is
    not there, and another KT may have its folder there."""
    source = Tree(tmp_path / "project")
    source.commit(**{"a.txt": "one\n"})
    source.write("open.txt", "not committed\n")
    own = make_own(str(source.root), tmp_path / "kt/buds", "bee")
    make_own(str(source.root), tmp_path / "other/buds", "ant")
    source.git("worktree", "add", "-q", "-b", "side", str(tmp_path / "disk"))
    copy = object.__new__(Tree)
    copy.root = tmp_path / own.root
    happened(source, copy)
    for folder in ("kt", "other", "disk"):
        shutil.rmtree(tmp_path / folder, onerror=_writable)

    make_own(str(source.root), tmp_path / "kt/buds", "cat")

    left = {"main", "side", "kt/ant", "kt/cat", *(() if goes else ("kt/bee",))}
    assert set(source.git("branch", "--format=%(refname:short)").split()) == left
    trees = source.git("worktree", "list", "--porcelain")
    assert set(re.findall("^branch refs/heads/(.*)$", trees, re.M)) == left - (
        {"kt/bee"} if happened is _beside_its_branch else set()
    )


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
