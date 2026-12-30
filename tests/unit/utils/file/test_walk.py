"""Walks and patterns: what is found, what is left out and what is never opened.

The rules of ``.gitignore`` themselves are in ``test_ignore.py``.
"""

import itertools
import os
import sys
from pathlib import Path

import pytest

from kohakuterrarium.utils.file import walk as file_walk
from kohakuterrarium.utils.file.walk import (
    Watch,
    iter_matching_files,
    iter_matching_files_stat,
    walk_dirs,
    walk_files,
)
from tests.helpers.system.links import link_folder

TREE = {
    ".gitignore": "*.log\n!keep.log\nbuild/\n",
    "a.py": "",
    "drop.log": "",
    "keep.log": "",
    ".hidden": {"h.py": ""},
    "__pycache__": {"c.pyc": ""},
    ".git": {"HEAD": "ref"},
    "node_modules": {"p": {"index.js": ""}},
    "own.egg-info": {"PKG": ""},
    "build": {"out.o": ""},
    "sub": {".gitignore": "*.tmp\n", "also.tmp": "", "drop.log": "", "x.py": ""},
}


def _build(root: Path, spec: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name, value in spec.items():
        if isinstance(value, dict):
            _build(root / name, value)
        else:
            (root / name).write_text(value, encoding="utf-8")


def _names(root: Path, paths) -> set[str]:
    return {path.relative_to(root).as_posix() for path in paths}


SEEN = {"a.py", "keep.log", "sub/x.py"}
IGNORED = {"drop.log", "build/out.o", "sub/also.tmp", "sub/drop.log"}
DOTTED = {".gitignore", ".hidden/h.py", "sub/.gitignore"}


@pytest.mark.parametrize(
    "options, files, folders",
    [
        ({}, SEEN, {".", "sub"}),
        ({"gitignore": False}, SEEN | IGNORED, {".", "sub", "build"}),
        ({"show_hidden": True}, SEEN | DOTTED, {".", "sub", ".hidden"}),
    ],
)
def test_what_a_walk_yields(tmp_path, options, files, folders):
    _build(tmp_path, TREE)
    assert _names(tmp_path, walk_files(tmp_path, **options)) == files
    assert _names(tmp_path, walk_dirs(tmp_path, **options)) == folders
    assert len(list(walk_files(tmp_path, cap=2, **options))) == 2


def test_an_ignored_folder_is_not_opened_and_rules_are_not_read_in_vain(
    tmp_path, monkeypatch
):
    _build(tmp_path, TREE)
    scandir, opened = file_walk.scandir, []
    monkeypatch.setattr(
        file_walk, "scandir", lambda path: opened.append(Path(path)) or scandir(path)
    )
    list(walk_files(tmp_path))
    list(walk_dirs(tmp_path))
    assert set(opened) == {tmp_path, tmp_path / "sub"}

    def forbidden(*_, **__):
        raise AssertionError("no rules were asked for")

    monkeypatch.setattr(Path, "read_text", forbidden)
    assert list(iter_matching_files(tmp_path, "**/*.py", gitignore=False))


@pytest.mark.parametrize(
    "links, found",
    [
        # up and back, more than once
        ({"a/up": ".", "b/up": "."}, set()),
        ({"a/out": ".."}, set()),
        ({"a/to_b": "b", "b/to_a": "a"}, set()),
        # to a folder of the walk: it is found at its own place, wherever the link is
        ({"0": "b", "b/z": "a"}, set()),
        # to one outside, or one that the walk leaves out: found under the first link
        ({"b/data": "../beside", "z": "../beside"}, {"z/o.py", "z/in/p.py"}),
        ({"b/h": ".hidden"}, {"b/h/h.py"}),
        (
            {"x": "../beside", "../beside/back": "a", "../beside/up": ".."},
            {"x/o.py", "x/in/p.py"},
        ),
    ],
)
def test_a_folder_that_links_lead_to_is_walked_once(tmp_path, links, found):
    root = tmp_path / "root"
    _build(tmp_path / "beside", {"o.py": "", "in": {"p.py": ""}})
    _build(root, {"a": {"a.py": ""}, "b": {"b.py": ""}, ".hidden": {"h.py": ""}})
    for link, target in links.items():
        link_folder(root / link, (root / target).resolve())
    files = list(itertools.islice(walk_files(root), 100))
    assert sorted(_names(root, files)) == sorted({"a/a.py", "b/b.py"} | found)
    assert len(files) == 2 + len(found)
    assert len(list(itertools.islice(walk_dirs(root), 100))) < 7
    for pattern in ("**/*.py", "a/**/*.py"):
        list(itertools.islice(iter_matching_files(root, pattern), 100))
    assert _names(root / "a", walk_files(root / "a")) >= {"a.py"}


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux has /proc")
def test_a_walk_from_the_top_leaves_out_what_the_kernel_shows_as_files():
    above, inside = Watch(), Watch()
    list(itertools.islice(walk_dirs(Path("/"), watch=above), 2))
    assert above.system == ["/proc", "/sys"] or above.system == ["/sys", "/proc"]
    folders = list(itertools.islice(walk_dirs(Path("/proc/self"), watch=inside), 5))
    assert len(folders) == 5 and "/proc" not in inside.system


def test_a_walk_that_ends_early_knows_what_it_did_not_look_at(tmp_path):
    _build(tmp_path, {"a": {"a.py": "", "in": {}}, "b": {"b.py": ""}, "c.py": ""})
    watch = Watch()
    files = walk_files(tmp_path, watch=watch)
    assert next(files).name == "c.py"
    assert next(files).name == "a.py"
    assert watch.unfinished() == [tmp_path / "a", tmp_path / "b"]
    watch.stop()
    assert list(files) == [] and not watch.cut
    late = Watch(until=0)
    assert list(walk_files(tmp_path, watch=late)) == [] and late.cut
    assert late.unfinished() == [tmp_path]


@pytest.mark.parametrize("fails", ["the folder", "its entry"])
def test_what_cannot_be_read_does_not_end_the_walk(tmp_path, monkeypatch, fails):
    _build(tmp_path, {"sub": {"a.py": ""}, "ok.py": ""})
    scandir = file_walk.scandir

    class _Entry:
        def __init__(self, entry):
            self.name, self.path, self._entry = entry.name, entry.path, entry
            self.is_symlink = entry.is_symlink

        def is_dir(self):
            if self.name == "sub":
                raise PermissionError("denied")
            return self._entry.is_dir()

    class _Listing(list):
        __enter__ = lambda self: self
        __exit__ = lambda self, *_: None

    def broken(path):
        if fails == "its entry":
            return _Listing(map(_Entry, scandir(path)))
        if Path(path).name == "sub":
            raise PermissionError("denied")
        return scandir(path)

    monkeypatch.setattr(file_walk, "scandir", broken)
    assert _names(tmp_path, walk_files(tmp_path)) == {"ok.py"}
    folders = {".", "sub"} if fails == "the folder" else {"."}
    assert _names(tmp_path, walk_dirs(tmp_path)) == folders


@pytest.mark.parametrize("pattern", ["**/*.log", "*.log", "src/**/*.log", "src/*.log"])
def test_a_pattern_follows_the_rules_of_ignore(tmp_path, pattern):
    logs = {"drop.log": "", "keep.log": ""}
    _build(tmp_path, {".gitignore": "*.log\n!keep.log\n", **logs, "src": logs})
    found = _names(tmp_path, iter_matching_files(tmp_path, pattern))
    assert found and all(name.endswith("keep.log") for name in found)
    everything = iter_matching_files(tmp_path, pattern, gitignore=False)
    assert any(name.endswith("drop.log") for name in _names(tmp_path, everything))


@pytest.mark.parametrize(
    "pattern, found",
    [
        ("**/*.{md,txt}", {"a.md", "n/b.txt", "n/{c}.md"}),
        ("*.{md,txt}", {"a.md"}),
        ("{n,o}/**/*.{txt,py}", {"n/b.txt", "o/d.py"}),
        ("{a,*}.md", {"a.md"}),
        ("n/{b,x{y,z}}.txt", {"n/b.txt"}),
        ("**/{c}.md", {"n/{c}.md"}),
    ],
)
def test_braces_stand_for_each_of_their_parts(tmp_path, pattern, found):
    files = {"a.md": "", "n": {"b.txt": "", "{c}.md": ""}, "o": {"d.py": ""}}
    _build(tmp_path, files)
    paths = list(iter_matching_files(tmp_path, pattern))
    assert _names(tmp_path, paths) == found
    assert len(paths) == len(found), "each file is found once"


@pytest.mark.parametrize("pattern", ["blocked/**/*.py", "blocked/*.py"])
def test_a_pattern_cannot_start_below_an_ignored_folder(tmp_path, pattern):
    blocked = {".gitignore": "!keep.py\n", "keep.py": ""}
    _build(
        tmp_path,
        {".gitignore": "blocked/\n!blocked/keep.py\n", "blocked": blocked},
    )
    assert list(iter_matching_files(tmp_path, pattern)) == []
    assert len(list(iter_matching_files(tmp_path, pattern, gitignore=False))) == 1


def test_a_walk_in_a_folder_of_a_repository_follows_the_rules_above(tmp_path):
    _build(
        tmp_path,
        {".git": {}, ".gitignore": "*.log\n", "src": {"drop.log": "", "ok.txt": ""}},
    )
    assert _names(tmp_path, walk_files(tmp_path / "src")) == {"src/ok.txt"}


@pytest.mark.parametrize(
    "pattern",
    [
        "*.py",
        "**/*.py",
        "**/a?py",
        "src/*/**/*.py",
        "src/p?g/**/*.py",
        "src/[pq]kg/**/*.py",
        "**/[ab].py",
        "**/[!a].py",
        "**/[a-c].py",
        "**/[]].py",
        "**/[[]x].py",
        "**/[z-a].py",
        "**/[-a].py",
        "**/[abc.py",
        "**/deep/**/*.py",
        "src/*/**/deep/**/*.py",
        "src/**/*.py",
        r"src\**\*.py",
        r"src/**\*.py",
        r"src\*\**\[ab].py",
        "missing/**/*.py",
    ],
)
def test_patterns_match_what_pathlib_matches(tmp_path, pattern):
    names = ("a.py", "b.py", "c.py", "].py", "[x].py", "-.py", "[abc.py", "axpy")
    for folder in ("", "src/pkg", "src/pkg/deep", "src/qkg/deep/more"):
        _build(tmp_path / folder, dict.fromkeys(names, ""))
    paths = tmp_path.glob(pattern.replace("\\", "/"))
    expected = {path for path in paths if path.is_file()}
    assert set(iter_matching_files(tmp_path, pattern)) == expected
    pairs = dict(iter_matching_files_stat(tmp_path, pattern))
    assert {path: path.stat().st_mtime_ns for path in expected} == {
        path: found.st_mtime_ns for path, found in pairs.items()
    }
    if expected:
        assert len(list(iter_matching_files(tmp_path, pattern, cap=2))) == 2
        assert len(list(iter_matching_files_stat(tmp_path, pattern, cap=2))) == 2


@pytest.mark.parametrize(
    "pattern, first", [("src/*/**/*.py", "src"), ("src/pkg/**/*.py", "src/pkg")]
)
def test_a_pattern_opens_only_the_folders_it_names(
    tmp_path, monkeypatch, pattern, first
):
    package = {"drop.py": "", "a.py": "", "note.md": ""}
    _build(
        tmp_path,
        {
            ".gitignore": "/src/pkg/drop.py\n",
            "src": {"pkg": package},
            "unrelated": {"x.py": ""},
        },
    )
    scandir, opened, asked = file_walk.scandir, [], []
    monkeypatch.setattr(
        file_walk, "scandir", lambda path: opened.append(Path(path)) or scandir(path)
    )
    stat = os.DirEntry.stat

    class _Entry:
        def __init__(self, entry):
            self.name, self.path, self.is_dir = entry.name, entry.path, entry.is_dir
            self.is_symlink, self._entry = entry.is_symlink, entry

        def stat(self, *, follow_symlinks=True):
            if follow_symlinks:
                asked.append(self.name)
            return stat(self._entry, follow_symlinks=follow_symlinks)

    found = {path.name for path in iter_matching_files(tmp_path, pattern)}
    assert found == {"a.py"}
    assert opened[0] == tmp_path / first
    assert all(path.is_relative_to(tmp_path / "src") for path in opened)
    # the times of a file are asked for only when it is one of the answer
    monkeypatch.setattr(file_walk, "scandir", lambda path: map(_Entry, scandir(path)))
    assert len(list(iter_matching_files_stat(tmp_path, pattern))) == 1
    assert asked == ["a.py"]
