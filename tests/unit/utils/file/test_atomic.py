"""``utils/file/atomic.py``: a file is replaced as a whole or stays as it was."""

import os

import pytest

from kohakuterrarium.utils.file import atomic
from kohakuterrarium.utils.file.atomic import read_json, write_atomic, write_json


def test_write_makes_folders_and_leaves_no_temporary_file(tmp_path):
    path = tmp_path / "a" / "b.json"
    write_json(path, {"名": [1, 2]})
    write_json(path, {"名": 3})
    assert read_json(path) == {"名": 3}
    assert [p.name for p in path.parent.iterdir()] == ["b.json"]


def test_failed_write_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "x"
    write_atomic(path, b"old")

    def refuse(*_):
        raise OSError("disk")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="disk"):
        write_atomic(path, b"new")
    assert path.read_bytes() == b"old"
    assert [p.name for p in tmp_path.iterdir()] == ["x"]


def test_write_waits_for_a_reader(tmp_path, monkeypatch):
    real, tries = os.replace, []

    def busy_twice(source, target):
        tries.append(target)
        if len(tries) < 3:
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(atomic.os, "replace", busy_twice)
    write_atomic(tmp_path / "x", b"new")
    assert (tmp_path / "x").read_bytes() == b"new"


def test_read_json_of_missing_and_broken_files(tmp_path):
    (tmp_path / "broken").write_text("{", encoding="utf-8")
    assert read_json(tmp_path / "missing") is None
    assert read_json(tmp_path / "broken") is None
