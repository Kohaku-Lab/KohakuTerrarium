"""Unit tests for :mod:`kohakuterrarium.utils.gitview`: what is reported."""

import hashlib
import os
import random
import shutil
import sys
from pathlib import Path

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.utils.gitview import changes as changes_mod
from kohakuterrarium.utils.gitview import file_diff, list_changes
from tests.helpers.packages.git_tree import Tree


def _files(tree, **kwargs):
    answer = list_changes(str(tree.root), **kwargs)
    assert answer["reason"] is None, answer
    return {row["path"]: row for row in answer["files"]}


def _lines(answer):
    return [
        (line["kind"][0], line["old"], line["new"], line["text"])
        for hunk in answer["hunks"]
        for line in hunk["lines"]
    ]


def test_every_kind_of_change_in_one_answer(tree):
    tree.write("dir/keep.txt", "one\nTWO\nthree\nfour\n")
    (tree.root / "old.txt").rename(tree.root / "dir/new name.txt")
    (tree.root / "gone.txt").unlink()
    tree.write("ünïcode 檔.txt", "a\nb\n")
    tree.write("-dash.txt", "x\n")
    tree.write("staged.txt", "s\n")
    tree.git("add", "staged.txt")
    tree.write("data.bin", b"\0\1\2")
    tree.write(".gitignore", "ignored/\n")
    tree.write("ignored/x.txt", "no\n")

    answer = list_changes(str(tree.root / "dir"))
    rows = {row["path"]: row for row in answer["files"]}

    assert answer["root"] == str(tree.root.resolve())
    assert answer["base"] == {
        "commit": tree.git("rev-parse", "HEAD"),
        "branch": "main",
    }
    assert set(rows) == {
        "dir/keep.txt",
        "dir/new name.txt",
        "gone.txt",
        "ünïcode 檔.txt",
        "-dash.txt",
        "staged.txt",
        "data.bin",
        ".gitignore",
    }
    keep = rows["dir/keep.txt"]
    assert (keep["status"], keep["added"], keep["removed"]) == ("modified", 2, 1)
    moved = rows["dir/new name.txt"]
    assert (moved["status"], moved["old_path"]) == ("renamed", "old.txt")
    assert rows["gone.txt"]["status"] == "deleted"
    assert rows["staged.txt"]["status"] == "added"
    assert (rows["ünïcode 檔.txt"]["added"], rows["-dash.txt"]["added"]) == (2, 1)
    assert rows["data.bin"]["binary"] is True
    assert rows["data.bin"]["added"] is None

    diff = file_diff(str(tree.root), "ünïcode 檔.txt")
    assert _lines(diff) == [("a", None, 1, "a"), ("a", None, 2, "b")]
    assert _lines(file_diff(str(tree.root), "-dash.txt")) == [("a", None, 1, "x")]
    assert _lines(file_diff(str(tree.root), "gone.txt")) == [("r", 1, None, "bye")]
    renamed = file_diff(str(tree.root), "dir/new name.txt", old_path="old.txt")
    assert (renamed["status"], renamed["hunks"]) == ("renamed", [])
    assert file_diff(str(tree.root), "data.bin")["binary"] is True


@pytest.mark.parametrize("seed", range(6))
def test_hunks_rebuild_the_new_file_from_the_old_one(tree, seed):
    """The numbers are checked against both files, not against Git's own text."""
    rng = random.Random(seed)
    old = [f"{i} {rng.random()}" for i in range(rng.randint(1, 120))]
    new = [line for line in old if rng.random() > 0.15]
    for _ in range(rng.randint(1, 8)):
        new.insert(rng.randint(0, len(new)), f"+ {rng.random()}")
    tree.commit(**{"f.txt": "\n".join(old) + "\n"})
    tree.write("f.txt", "\n".join(new) + "\n")

    answer = file_diff(str(tree.root), "f.txt", context=rng.choice([0, 3, 500]))

    rebuilt, taken = [], 0
    for hunk in answer["hunks"]:
        body = hunk["lines"]
        assert sum(x["old"] is not None for x in body) == hunk["old_lines"]
        assert sum(x["new"] is not None for x in body) == hunk["new_lines"]
        first = next((x["old"] for x in body if x["old"]), hunk["old_start"] + 1)
        rebuilt += old[taken : first - 1]
        taken = first - 1
        for line in body:
            if line["old"] is not None:
                assert old[line["old"] - 1] == line["text"]
                taken = line["old"]
            if line["new"] is not None:
                assert new[line["new"] - 1] == line["text"]
                rebuilt.append(line["text"])
    assert rebuilt + old[taken:] == new


def test_line_endings_follow_the_repository(tree):
    tree.commit(**{"a.txt": "one\ntwo\n", "b.txt": "one\ntwo\n"})
    tree.write("a.txt", "one\r\ntwo\r\n")
    # A changed line ending is a change, and is told apart from its text.
    plain = file_diff(str(tree.root), "a.txt")
    assert [(x["text"], x.get("cr", False)) for x in plain["hunks"][0]["lines"]] == [
        ("one", False),
        ("two", False),
        ("one", True),
        ("two", True),
    ]
    # With conversion on, the same file is unchanged and an edit shows only itself.
    tree.git("config", "core.autocrlf", "true")
    assert "a.txt" not in _files(tree)
    tree.write("a.txt", "one\r\nTWO\r\n")
    assert _files(tree)["a.txt"]["added"] == 1


def test_missing_final_newline_and_lone_carriage_return(tree):
    tree.commit(**{"a.txt": "one\ntwo"})
    tree.write("a.txt", "one\rx\ntwo\n")
    lines = file_diff(str(tree.root), "a.txt")["hunks"][0]["lines"]
    assert [x["text"] for x in lines] == ["one", "two", "one\rx", "two"]
    assert [x.get("no_newline", False) for x in lines] == [False, True, False, False]


def test_before_the_first_commit_every_file_is_new(make_tree):
    fresh = make_tree()
    fresh.write("a.txt", "1\n")
    answer = list_changes(str(fresh.root))
    assert answer["base"] == {"commit": None, "branch": "main"}
    assert [(r["path"], r["status"]) for r in answer["files"]] == [("a.txt", "added")]


def test_detached_packed_and_removed_from_the_index(tree):
    tree.git("pack-refs", "--all")
    tree.git("rm", "-q", "--cached", "gone.txt")
    # The file is still there and unchanged, so there is nothing to show.
    assert _files(tree) == {}
    tree.git("checkout", "-q", "--detach")
    assert list_changes(str(tree.root))["base"] == {
        "commit": tree.git("rev-parse", "HEAD"),
        "branch": None,
    }


@pytest.mark.parametrize("option", ["--ref-format=reftable", "--object-format=sha256"])
def test_other_storage_formats(make_tree, option):
    try:
        repo = make_tree("other", option)
    except AssertionError:
        pytest.skip("this git does not know the format")
    repo.commit(**{"a.txt": "1\n"})
    repo.write("a.txt", "2\n")
    linked = repo.root.parent / "linked"
    repo.git("worktree", "add", "-q", "-b", "side", str(linked))
    Path(linked, "a.txt").write_text("3\n", encoding="utf-8")
    assert list(_files(repo)) == ["a.txt"]
    side = list_changes(str(linked))
    assert side["base"]["commit"] == repo.git("rev-parse", "HEAD")
    assert side["base"]["branch"] == "side"
    assert [r["path"] for r in side["files"]] == ["a.txt"]


def test_a_conflict_is_reported_once_and_readable(tree):
    tree.git("checkout", "-q", "-b", "side")
    tree.commit(**{"gone.txt": "side\n"})
    tree.git("checkout", "-q", "main")
    tree.commit(**{"gone.txt": "main\n"})
    tree.git("merge", "side", check=False)
    assert _files(tree)["gone.txt"]["status"] == "conflicted"
    texts = [t for *_, t in _lines(file_diff(str(tree.root), "gone.txt"))]
    assert "side" in texts and "=======" in texts


def test_a_file_and_a_folder_that_swap_places(tree):
    (tree.root / "gone.txt").unlink()
    tree.write("gone.txt/inner.txt", "x\n")
    (tree.root / "dir/keep.txt").unlink()
    (tree.root / "dir").rmdir()
    tree.write("dir", "y\n")
    rows = _files(tree)
    assert {p: r["status"] for p, r in rows.items()} == {
        "dir": "added",
        "dir/keep.txt": "deleted",
        "gone.txt": "deleted",
        "gone.txt/inner.txt": "added",
    }
    shown = {p: [t for *_, t in _lines(file_diff(str(tree.root), p))] for p in rows}
    assert shown == {
        "dir": ["y"],
        "dir/keep.txt": ["one", "two", "three"],
        "gone.txt": ["bye"],
        "gone.txt/inner.txt": ["x"],
    }


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes and names")
def test_posix_modes_links_and_names(tree):
    os.chmod(tree.root / "gone.txt", 0o755)
    os.symlink("/etc/passwd", tree.root / "link")
    names = ['a"b\n.txt', ":(glob)*.txt", "tab\t.txt", "back\\slash"]
    for name in names:
        tree.write(name, "x\n")
    rows = _files(tree)
    assert rows["gone.txt"]["mode_changed"] is True
    assert rows["link"]["kind"] == "symlink"
    assert _lines(file_diff(str(tree.root), "link")) == [("a", None, 1, "/etc/passwd")]
    for name in names:
        assert rows[name]["added"] == 1
        assert _lines(file_diff(str(tree.root), name)) == [("a", None, 1, "x")]


@pytest.mark.skipif(sys.platform != "linux", reason="needs byte file names")
def test_a_name_that_is_not_text_is_listed_but_not_offered(tree):
    with open(os.fsencode(tree.root) + b"/\xff.txt", "wb") as handle:
        handle.write(b"x\n")
    assert _files(tree)["\\xff.txt"]["readable"] is False


def test_worktrees_submodules_and_nested_repositories(tree, make_tree):
    other = make_tree("other")
    other.commit(**{"sub.txt": "1\n"})
    tree.git("-c", "protocol.file.allow=always", "submodule", "add", "-q",
             str(other.root), "libs/sub")  # fmt: skip
    tree.commit()
    linked = tree.root.parent / "linked"
    tree.git("worktree", "add", "-q", "-b", "side", str(linked))
    nested = make_tree("repo/nested")
    nested.commit(**{"n.txt": "1\n"})
    nested.write("n.txt", "2\n")
    (tree.root / "libs/sub/sub.txt").write_text("2\n", encoding="utf-8")
    (linked / "gone.txt").write_text("changed\n", encoding="utf-8")

    answer = list_changes(str(tree.root))
    repos = {(Path(r["root"]).name, r["kind"], r["branch"]) for r in answer["repos"]}
    assert repos == {
        ("repo", "main", "main"),
        ("linked", "worktree", "side"),
        ("sub", "submodule", "main"),
        ("nested", "nested", "main"),
    }
    # Work inside another repository is not mixed into this one's list.
    assert answer["files"] == []
    for entry in answer["repos"][1:]:
        inner = list_changes(str(tree.root), entry["root"])
        assert inner["root"] == entry["root"]
        assert len(inner["files"]) == 1
        name = inner["files"][0]["path"]
        diff = file_diff(str(tree.root), name, root=entry["root"])
        assert diff["status"] == "modified"
    # From the linked worktree, the main one is offered too.
    back = list_changes(str(linked))
    assert back["repos"][1]["root"] == str(tree.root.resolve())
    # A new commit in the submodule is a change of the outer repository.
    sub = tree.root / "libs/sub"
    tree.git("-C", str(sub), "-c", "user.name=t", "-c", "user.email=t@e.c",
             "commit", "-qam", "x")  # fmt: skip
    assert _files(tree)["libs/sub"]["kind"] == "submodule"


def test_only_repositories_of_the_workspace_can_be_named(tree, make_tree):
    stranger = make_tree("stranger")
    stranger.commit(**{"secret.txt": "1\n"})
    # A registration the other side does not confirm gives no access.
    admin = tree.root / ".git/worktrees/fake"
    admin.mkdir(parents=True)
    (admin / "gitdir").write_text(str(stranger.root / ".git"), encoding="utf-8")
    for root in (
        str(stranger.root),
        str(tree.root / ".." / "stranger"),
        "relative",
        "\0",
        str(tree.root / "dir"),
    ):
        with pytest.raises(InvalidRequestError):
            list_changes(str(tree.root), root)
        with pytest.raises(InvalidRequestError):
            file_diff(str(tree.root), "secret.txt", root=root)


@pytest.mark.parametrize(
    "path", ["", "../x", "/etc/passwd", "a/../../x", ".git/config", "a//b", "x\0", "."]
)
def test_paths_that_leave_the_tree_are_refused(tree, path):
    with pytest.raises(InvalidRequestError):
        file_diff(str(tree.root), path)
    with pytest.raises(InvalidRequestError):
        file_diff(str(tree.root), "gone.txt", old_path=path or "..")


def test_a_folder_of_projects_lists_them(tree):
    parent = tree.root.parent
    answer = list_changes(str(parent))
    assert (answer["base"], answer["reason"]) == (None, "not_a_repository")
    assert [r["root"] for r in answer["repos"]] == [str(tree.root.resolve())]
    tree.write("gone.txt", "x\n")
    assert list_changes(str(parent), answer["repos"][0]["root"])["files"]


def test_missing_folder_and_missing_program_are_reasons(tree, monkeypatch):
    assert list_changes(str(tree.root / "nope"))["reason"] == "no_working_dir"
    assert list_changes("")["reason"] == "no_working_dir"
    assert file_diff("", "a")["reason"] == "no_working_dir"
    monkeypatch.setenv("PATH", "")
    assert list_changes(str(tree.root))["reason"] == "no_git"


def test_limits_are_marked(tree, monkeypatch):
    monkeypatch.setattr(changes_mod, "MAX_FILES", 3)
    monkeypatch.setattr(changes_mod, "MAX_LINES", 10)
    monkeypatch.setattr(changes_mod, "BIG_FILE", 50_000)
    for i in range(6):
        tree.write(f"n{i}.txt", "x\n")
    answer = list_changes(str(tree.root))
    assert (len(answer["files"]), answer["truncated"]) == (3, True)
    tree.write("n0.txt", "y" * 9000 + "\n" + "x\n" * 40)
    diff = file_diff(str(tree.root), "n0.txt")
    assert diff["truncated"] is True
    lines = diff["hunks"][0]["lines"]
    assert len(lines) == 10
    assert (len(lines[0]["text"]), lines[0]["cut"]) == (2000, True)
    tree.write("n0.txt", "z\n" * 40_000)
    assert file_diff(str(tree.root), "n0.txt")["reason"] == "too_large"
    row = next(r for r in list_changes(str(tree.root))["files"])
    assert (row["path"], row["binary"], row["added"]) == ("n0.txt", True, None)


def test_the_repository_is_left_untouched(tree):
    tree.write("new.txt", "x\n")
    tree.write("gone.txt", "changed\n")

    def state():
        files = sorted(p for p in (tree.root / ".git").rglob("*") if p.is_file())
        return [
            (str(p), hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in files
        ]

    before = state()
    assert len(_files(tree)) == 2
    file_diff(str(tree.root), "new.txt")
    assert state() == before


def test_a_split_index_is_read(tree):
    tree.git("update-index", "--split-index")
    tree.write("gone.txt", "changed\n")
    assert list(_files(tree)) == ["gone.txt"]


def test_borrowed_objects_on_this_machine_are_read(tree, tmp_path):
    borrower = Tree(tmp_path / "borrower")
    borrower.git("fetch", "-q", str(tree.root), "main")
    objects = tree.root / ".git/objects"
    shutil.rmtree(borrower.root / ".git/objects", onerror=_make_writable)
    info = borrower.write(".git/objects/info/alternates", f"{objects.as_posix()}\n")
    assert info.exists()
    borrower.write(".git/refs/heads/main", tree.git("rev-parse", "HEAD") + "\n")
    borrower.git("reset", "-q", "--hard")
    borrower.write("gone.txt", "changed\n")
    assert list(_files(borrower)) == ["gone.txt"]


def _make_writable(function, path, _error):
    os.chmod(path, 0o700)
    function(path)


def test_a_worktree_with_relative_links(tree):
    linked = tree.root.parent / "linked"
    tree.git("worktree", "add", "-q", "-b", "side", str(linked))
    admin = tree.root / ".git/worktrees/linked"
    # Windows hides this file and refuses to open a hidden one for writing.
    (linked / ".git").unlink()
    (linked / ".git").write_text(
        "gitdir: ../repo/.git/worktrees/linked\n", encoding="utf-8"
    )
    (admin / "gitdir").write_text("../../../../linked/.git\n", encoding="utf-8")
    (linked / "gone.txt").write_text("changed\n", encoding="utf-8")
    entry = list_changes(str(tree.root))["repos"][1]
    assert (entry["kind"], entry["branch"]) == ("worktree", "side")
    assert [r["path"] for r in list_changes(entry["root"])["files"]] == ["gone.txt"]


def test_gitmodules_cannot_point_outside(tree, make_tree):
    outside = make_tree("outside")
    outside.commit(**{"x": "1\n"})
    paths = ["../outside", outside.root.as_posix(), "missing", ""]
    tree.write(".gitmodules", "".join(f'[submodule "s"]\npath = {p}\n' for p in paths))
    assert [r["kind"] for r in list_changes(str(tree.root))["repos"]] == ["main"]
