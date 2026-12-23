"""Unit tests for :mod:`kohakuterrarium.utils.file.parsed`."""

import json
import os
import time

import pytest

from kohakuterrarium.utils.file.parsed import ParsedFile


class _Counted:
    def __init__(self):
        self.parsed = []

    def __call__(self, text):
        self.parsed.append(text)
        return json.loads(text)


def _write(path, value, *, age: float = 60.0) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")
    then = time.time() - age
    os.utime(path, (then, then))


class TestParsedFile:
    def test_an_unchanged_file_is_parsed_once_and_every_caller_owns_its_copy(
        self, tmp_path
    ):
        parse, path = _Counted(), tmp_path / "a.json"
        _write(path, {"models": ["one"]})
        file = ParsedFile(parse)
        first = file.read(path)
        first["models"].append("mine")
        assert file.read(path) == file.read(path) == {"models": ["one"]}
        assert len(parse.parsed) == 1

    def test_a_change_of_the_same_length_is_seen_at_once(self, tmp_path):
        # Two writes within one step of the clock leave size and time the same.
        path, file = tmp_path / "a.json", ParsedFile(json.loads)
        path.write_text('"one"', encoding="utf-8")
        stamp = os.stat(path).st_mtime_ns
        assert file.read(path) == "one"
        path.write_text('"two"', encoding="utf-8")
        os.utime(path, ns=(stamp, stamp))
        assert file.read(path) == "two"

    def test_a_replaced_file_and_another_path_are_read_anew(self, tmp_path):
        path, file = tmp_path / "a.json", ParsedFile(json.loads)
        _write(path, "one")
        assert file.read(path) == "one"
        stamp = os.stat(path).st_mtime_ns
        _write(tmp_path / "new.json", "two")
        os.utime(tmp_path / "new.json", ns=(stamp, stamp))
        os.replace(tmp_path / "new.json", path)
        assert file.read(path) == "two"
        _write(tmp_path / "b.json", "six")
        assert file.read(tmp_path / "b.json") == "six"

    def test_a_failure_is_raised_each_time_and_the_repair_is_seen(self, tmp_path):
        path, file = tmp_path / "a.json", ParsedFile(json.loads)
        with pytest.raises(FileNotFoundError):
            file.read(path)
        path.write_text("{", encoding="utf-8")
        os.utime(path, (1, 1))
        for _ in range(2):
            with pytest.raises(json.JSONDecodeError):
                file.read(path)
        _write(path, {})
        assert file.read(path) == {}
