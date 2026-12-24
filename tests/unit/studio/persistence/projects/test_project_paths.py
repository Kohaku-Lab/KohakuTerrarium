"""One folder is one project, however its path is written."""

import hashlib
import os

import pytest

from kohakuterrarium.studio.persistence.projects import paths as paths_mod
from kohakuterrarium.studio.persistence.projects.paths import (
    ancestors,
    clean_path,
    default_name,
    normalize_node,
    normalize_path,
    project_id,
    public_node,
)


@pytest.mark.parametrize(
    "raw, node",
    [(None, ""), ("  ", ""), ("_host", ""), (" worker-1 ", "worker-1")],
)
def test_the_machine_of_a_project(raw, node):
    assert normalize_node(raw) == node
    assert public_node(node) == (node or None)


@pytest.mark.parametrize(
    "raw, node, windows, shown, key",
    [
        ("/Home/u/repo///", "", False, "/Home/u/repo", "/Home/u/repo"),
        ("///", "", False, "/", "/"),
        ("   ", "", False, "", ""),
        ("~/repo/", "", False, "/home/me/repo", "/home/me/repo"),
        # The folder of the user of another machine is not known here.
        ("~/repo", "w1", False, "~/repo", "~/repo"),
        ("C:/Users/Me/Repo/", "", True, r"C:\Users\Me\Repo", r"c:\users\me\repo"),
        ("c:\\users/me/repo\\", "", True, r"c:\users\me\repo", r"c:\users\me\repo"),
        ("C:", "", True, "C:\\", "c:\\"),
        # Saved on Windows, before KT went to a computer with another system.
        ("C:/Users/Me/Repo", "", False, r"C:\Users\Me\Repo", r"c:\users\me\repo"),
        # A worker's paths have the shape of its system, not of this one.
        ("D:\\Work\\", "w1", False, r"D:\Work", r"d:\work"),
        ("/srv/Work", "w1", True, "/srv/Work", "/srv/Work"),
    ],
)
def test_how_a_path_is_shown_and_compared(monkeypatch, raw, node, windows, shown, key):
    monkeypatch.setattr(paths_mod, "LOCAL_WINDOWS", windows)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, "/home/me")
    assert normalize_path(raw, node) == (shown, key)


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges")
def test_a_link_stays_the_path_it_was_given_as(tmp_path):
    (tmp_path / "real").mkdir()
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "real")
    assert clean_path(str(link), "", windows=False) == str(link)


@pytest.mark.parametrize(
    "path, windows, above, name",
    [
        ("/a/b/c", False, ["/a/b", "/a", "/"], "c"),
        ("/", False, [], "/"),
        ("c:\\a\\b", True, ["c:\\a", "c:\\"], "b"),
        ("C:\\", True, [], "C:\\"),
        (r"\\srv\share\x", True, [r"\\srv\share"], "x"),
    ],
)
def test_the_folders_above_and_the_name(path, windows, above, name):
    assert ancestors(path, "", windows=windows) == above
    assert default_name(path, "", windows=windows) == name


def test_the_id_is_the_same_after_every_start():
    """The saved projects and links to them carry it."""
    digest = hashlib.sha1(b"w1\0/srv/app").hexdigest()[:12]
    assert project_id("w1", "/srv/app") == "p_" + digest
    assert project_id("", "/srv/app") != project_id("w1", "/srv/app")
