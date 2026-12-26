"""Which file a session name means."""

import os

import pytest

from kohakuterrarium.studio.persistence.viewer.paths import (
    all_session_files,
    is_session_file_name,
    resolve_session_path,
    scan_session_files,
)


@pytest.fixture
def folder(tmp_path):
    """Makes a session folder with these files in it."""

    def make(*files: str):
        for name in files:
            (tmp_path / name).parent.mkdir(exist_ok=True)
            (tmp_path / name).write_bytes(b"x")
        return tmp_path

    return make


@pytest.mark.parametrize("sep", ["/"] + (["\\"] if os.name == "nt" else []))
def test_a_name_with_a_folder_part_names_no_session(tmp_path, sep):
    mine, theirs = tmp_path / "mine", tmp_path / "theirs"
    for folder in (mine, theirs):
        folder.mkdir()
        (folder / "s.kohakutr").touch()
        (folder / "t.kohakutr.v2").touch()
    assert resolve_session_path("s", mine) == mine / "s.kohakutr"
    for name in ("s", "t"):
        for asked in (f"..{sep}theirs{sep}{name}", str(theirs / name)):
            assert resolve_session_path(asked, mine) is None, asked


def test_a_name_is_no_pattern(folder):
    """Deleting the session ``*`` would delete any one of them."""
    sessions = folder("alice.kohakutr.v2", "bob.kohakutr.v3")
    for name in ("*", "?lice", "[ab]*"):
        assert resolve_session_path(name, sessions) is None, name


@pytest.mark.parametrize(
    "files, found",
    [
        (["alice.kohakutr", "alice.kohakutr.v2", "alice.kohakutr.v3"], -1),
        (["alice.kt", "alice.kt-v4"], -1),
        ([f"mirror/alice.kohakutr{end}" for end in ("", ".v2", ".v3", ".v10")], -1),
        # A part of the name, when only one session has it.
        (["my-alice-run.kohakutr"], 0),
        (["alice-one.kohakutr", "alice-two.kohakutr"], None),
    ],
)
def test_the_newest_file_of_the_one_session_meant(folder, files, found):
    sessions = folder(*files)
    wanted = None if found is None else sessions / files[found]
    assert resolve_session_path("alice", sessions) == wanted


def test_exact_lookup_takes_no_part_of_a_name(folder):
    sessions, name = folder("alice-in-wonderland.kohakutr"), "alice-in-wonderland"
    assert resolve_session_path("wonderland", sessions, partial=False) is None
    found = resolve_session_path(name, sessions, partial=False)
    assert found == sessions / f"{name}.kohakutr"


@pytest.mark.parametrize(
    "is_one, names",
    [
        (True, "a.kohakutr b.kohakutr.v2 c.kt .hidden.kohakutr"),
        (False, "a.txt a.kohakutr-wal a.kohakutr-shm a.artifacts kohakutr"),
        (False, "a.kohakutr.v3-wal a.kohakutr.v3.lock a.kohakutr.v3.drives"),
        (False, "a.kohakutr.v3.drives.migrate-lock a.kohakutr.v a.kohakutr.vnext"),
    ],
)
def test_which_files_are_sessions(is_one, names):
    assert {is_session_file_name(name) for name in names.split()} == {is_one}


def test_the_scan_tells_size_time_and_use_of_each_file(folder):
    sessions = folder("a.kohakutr", "b.kohakutr", "b.kohakutr-wal", "mirror/c.kohakutr")
    folder("mirror/notes.txt")
    found = {one.path.name: one for one in scan_session_files(sessions)}
    assert {path.name for path in all_session_files(sessions)} == found.keys()
    assert {name: one.in_use for name, one in found.items()} == {
        "a.kohakutr": False,
        "b.kohakutr": True,
        "c.kohakutr": False,
    }
    alone = found["a.kohakutr"]
    assert alone.stat.st_size == 1
    assert alone.stat.st_mtime == alone.path.stat().st_mtime
