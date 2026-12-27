"""Behavior of per-search .gitignore scope, ordering and caching."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from kohakuterrarium.utils.file.ignore import GitIgnoreFilter
from kohakuterrarium.utils.file.walk import iter_matching_files


@pytest.mark.parametrize("marker", ["directory", "file"])
def test_repository_boundary_limits_ancestor_rules(tmp_path, marker):
    (tmp_path / ".gitignore").write_text("*.txt\n", encoding="utf-8")
    repo = tmp_path / "repo"
    sub = repo / "src"
    sub.mkdir(parents=True)
    if marker == "directory":
        (repo / ".git").mkdir()
    else:
        (repo / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    ignore = GitIgnoreFilter(sub)
    assert ignore.is_ignored(sub / "drop.log", False)
    assert not ignore.is_ignored(sub / "keep.txt", False)
    assert not ignore.is_ignored(tmp_path / "outside.log", False)


def test_non_repository_starts_at_search_root(tmp_path):
    (tmp_path / ".gitignore").write_text("*.log\n", encoding="utf-8")
    sub = tmp_path / "src"
    sub.mkdir()
    assert not GitIgnoreFilter(sub).is_ignored(sub / "keep.log", False)


def test_rules_are_read_once_per_search_and_refreshed_next_search(
    tmp_path, monkeypatch
):
    rule = tmp_path / ".gitignore"
    rule.write_text("*.log\n", encoding="utf-8")
    original = Path.read_text
    reads = []

    def read(path, *args, **kwargs):
        reads.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    ignore = GitIgnoreFilter(tmp_path)
    for index in range(100):
        assert ignore.is_ignored(tmp_path / f"{index}.log", False)
    assert reads.count(rule) == 1
    rule.write_text("!*.log\n", encoding="utf-8")
    assert not GitIgnoreFilter(tmp_path).is_ignored(tmp_path / "0.log", False)
    assert reads.count(rule) == 2


def test_excluded_parent_prevents_reading_child_rules(tmp_path, monkeypatch):
    (tmp_path / ".gitignore").write_text(
        "blocked/\n!blocked/keep.log\n", encoding="utf-8"
    )
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    (blocked / ".gitignore").write_text("!keep.log\n", encoding="utf-8")
    original = Path.read_text

    def read(path, *args, **kwargs):
        assert path.parent != blocked
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    assert GitIgnoreFilter(tmp_path).is_ignored(blocked / "keep.log", False)


def test_unreadable_rules_do_not_abort_search(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_text", denied)
    assert not GitIgnoreFilter(tmp_path).is_ignored(tmp_path / "keep.txt", False)


def test_case_handling_preserves_platform_fnmatch_convention(tmp_path):
    (tmp_path / ".gitignore").write_text("*.LOG\n", encoding="utf-8")
    ignore = GitIgnoreFilter(tmp_path)
    assert ignore.is_ignored(tmp_path / "test.LOG", False)
    assert ignore.is_ignored(tmp_path / "test.log", False) == (os.name == "nt")


FILES = [
    "temp/a.py",
    "artifacts/out/b.py",
    "src/temp/a.py",
    "src/cache/a.py",
    "src/mod.ts",
    "drop.log",
    "keep.log",
    "blocked/keep.log",
    "blocked/drop.log",
    "src/keep.log",
    "src/drop.log",
    "src/deep/drop.log",
    "src/deep/keep.log",
    "#literal",
    "!literal",
    " leading",
    "a1.log",
    "aX.log",
    "ok.txt",
    "m.pyc",
    "x.pycod",
]
RULES = [
    "/temp/\nartifacts/out/\n",
    "*.log\n!keep.log\n",
    "blocked/\n!blocked/keep.log\n",
    "blocked/*\n!blocked/keep.log\n",
    "*\n!src/\nsrc/*\n!src/keep.log\n",
    "**/cache/\n",
    "# comment\n\\#literal\n\\!literal\n leading\n",
    "bad\\\n*.log\n",
    "/a[0-9].log\n",
    "a?.log\n*.py[cod]\n",
    "src/\n!src/\n*.log\n!keep.log\n",
    "src/**\n",
    "src/**/keep.log\n**/*.ts\n",
    "src/*/\n",
    "*.log\n!*/\n",
    "src/**/\n",
    "**/src/**/\n",
    "**/keep.log\n",
    "temp\ncache/a.py\n/\n",
    "src/**\n!src/*\n",
    "*\n!*/\n!keep.log\n",
    "src/**\n!src/deep/\n!src/deep/keep.log\n",
    "a/b/\n",
]


def test_rule_combinations_agree_with_git(tmp_path):
    git = shutil.which("git")
    if git is None:
        pytest.skip("Git is only needed as a test oracle")
    subprocess.run(
        [git, "-c", "init.templateDir=", "init", "-q", str(tmp_path)], check=True
    )
    # Elsewhere than on Windows this is one folder of that name.
    files = FILES if os.name == "nt" else [*FILES, "a\\b/x.py"]
    for relative in files:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    (tmp_path / "src/.gitignore").write_text(
        "!drop.log\n/deep/keep.log\n", encoding="utf-8"
    )
    ask = [git, "-C", str(tmp_path), "-c", "core.excludesFile="]
    ask += ["check-ignore", "--no-index", "-z", "--stdin"]
    for rules in RULES:
        (tmp_path / ".gitignore").write_text(rules, encoding="utf-8")
        result = subprocess.run(
            ask, input=("\0".join(files) + "\0").encode(), capture_output=True
        )
        assert result.returncode in (0, 1), result.stderr
        expected = set(result.stdout.decode().split("\0")) - {""}
        ignore = GitIgnoreFilter(tmp_path)
        paths = {relative: tmp_path / relative for relative in files}
        one = {name for name, path in paths.items() if ignore.is_ignored(path, False)}
        listed = {
            name
            for name, path in paths.items()
            if ignore.prepare_dir(path.parent)(path.name, False)
        }
        assert (one, listed) == (expected, expected), rules


def test_only_a_folder_matches_a_rule_for_folders(tmp_path):
    (tmp_path / ".gitignore").write_text("cache/\n", encoding="utf-8")
    ignore = GitIgnoreFilter(tmp_path)
    listed = ignore.prepare_dir(tmp_path)
    for folder in (True, False):
        assert ignore.is_ignored(tmp_path / "cache", folder) is folder
        assert listed("cache", folder) is folder


def test_a_walk_above_the_repository_ends(tmp_path):
    (tmp_path / ".git").mkdir()
    work = tmp_path / "proj" / "work"
    work.mkdir(parents=True)
    for file in (work / "in.py", tmp_path / "proj/lib.py", tmp_path / "outer.py"):
        file.write_text("")
    found = {path.name for path in iter_matching_files(work, "../../**/*.py")}
    assert found == {"outer.py", "lib.py", "in.py"}
