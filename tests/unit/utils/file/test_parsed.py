"""Unit tests for :mod:`kohakuterrarium.utils.file.parsed`."""

import json
import math
import os
import time
from pathlib import Path

import pytest

from kohakuterrarium.utils.file import atomic
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.timing.found_at import reading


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

    def test_while_a_file_is_held_it_shows_what_was_read_or_written_last(
        self, tmp_path, monkeypatch
    ):
        path, other = tmp_path / "a.json", tmp_path / "b.json"
        file = ParsedFile(json.loads)
        _write(path, "read")
        _write(other, "never read")
        file.read(path)

        def refuse(self, *_args, **_kwargs):
            raise PermissionError(13, "another program has it", str(self))

        def shown():
            with monkeypatch.context() as held:
                held.setattr(atomic, "PATIENCE_SECONDS", 0)
                held.setattr(Path, "open", refuse)
                with reading() as this:
                    value = file.read_to_show(path)
                with pytest.raises(PermissionError):
                    file.read(path)
                with pytest.raises(PermissionError):
                    file.read_to_show(other)
            return value, this.again_at < math.inf

        _write(path, "by another program")
        assert shown() == ("read", True)
        _write(path, "written by this one")
        file.wrote(path, path.read_text("utf-8"))
        assert shown() == ("written by this one", True)
        with reading() as this:
            assert file.read_to_show(path) == "written by this one"
        assert this.again_at == math.inf

        path.unlink()
        with pytest.raises(FileNotFoundError):
            file.read_to_show(path)
