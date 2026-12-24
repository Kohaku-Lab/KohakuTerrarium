"""``session/files.py``: one session, whatever format its file has."""

import os
from pathlib import Path

import pytest

from kohakuterrarium.session.files import (
    is_session_file_name,
    lasting_path,
    newest_sessions,
    normalize_session_stem,
    same_session,
    session_key,
)


@pytest.mark.parametrize(
    "name, stem",
    [
        ("a.kohakutr", "a"),
        ("a.kohakutr-v4", "a"),
        ("a.v2.kohakutr.v12", "a.v2"),
        ("a.v2.kohakutr", "a.v2"),
        ("a.kt", "a"),
        ("a.kt.v3", "a"),
        ("a.kt-v4", "a"),
    ],
)
def test_every_format_has_the_name_of_the_session(name, stem):
    assert is_session_file_name(name)
    assert normalize_session_stem(Path(name)) == stem


@pytest.mark.parametrize(
    "name",
    ["a.kohakutr.lock", "a.kohakutr-v4-wal", "a.kohakutr-v4.drives", "a.kohakutr.vx"],
)
def test_companions_are_no_sessions(name):
    assert not is_session_file_name(name)


def test_a_path_stays_when_the_format_changes(tmp_path):
    old, new = tmp_path / "a.kohakutr", tmp_path / "a.kohakutr-v4"
    assert lasting_path(new) == lasting_path(old) == str(old)
    assert lasting_path("") == ""
    assert same_session(old, new) and session_key(old) == session_key(str(new))
    assert same_session(new, tmp_path / "x" / ".." / "a.kohakutr.v3")
    assert not same_session(old, tmp_path / "a-fork.kohakutr-v4")
    assert not same_session(tmp_path / "a.v2.kohakutr", old)


def test_the_newest_format_stands_for_a_session(tmp_path):
    ages = {
        "old.kohakutr": 1,
        "converted.kohakutr": 2,
        "converted.kohakutr-v4": 9,
        "converted.kohakutr.v3": 3,
        "fork.kohakutr-v4": 5,
        "converted.kohakutr-v4.drives": 10,
        "ancient.kt": 0,
    }
    for name, age in ages.items():
        (tmp_path / name).touch()
        os.utime(tmp_path / name, (100 + age, 100 + age))
    (tmp_path / "folder.kohakutr").mkdir()
    assert [path.name for path in newest_sessions(tmp_path)] == [
        "converted.kohakutr-v4",
        "fork.kohakutr-v4",
        "old.kohakutr",
        "ancient.kt",
    ]
