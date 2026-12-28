"""``utils/file/atomic.py``: a file is replaced as a whole or stays as it was."""

import ctypes
import math
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from kohakuterrarium.utils.file import atomic
from kohakuterrarium.utils.file.atomic import (
    read_json,
    remove_file,
    write_atomic,
    write_json,
)
from kohakuterrarium.utils.timing.found_at import reading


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


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses a reader")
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


@pytest.mark.skipif(os.name != "nt", reason="elsewhere nobody is in the way")
@pytest.mark.parametrize("read_only", [False, True])
def test_a_file_that_a_scanner_has_open_all_the_time_is_replaced(tmp_path, read_only):
    """What the user saves is lost while a scanner takes its time."""
    path = tmp_path / "x"
    path.write_bytes(b"old")
    if read_only:
        path.chmod(0o444)
    system = ctypes.WinDLL("kernel32")
    system.CreateFileW.restype = ctypes.c_void_p
    # To read, shared with everybody, as scanners and programs that sync open a file.
    scanned = system.CreateFileW(str(path), 0x80000000, 7, None, 3, 0, None)
    try:
        if read_only:
            with pytest.raises(PermissionError):
                write_atomic(path, b"new")
        else:
            write_atomic(path, b"new")
        assert path.read_bytes() == (b"old" if read_only else b"new")
        assert [p.name for p in tmp_path.iterdir()] == ["x"]
    finally:
        system.CloseHandle(ctypes.c_void_p(scanned))
        path.chmod(0o666)


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses a reader")
def test_a_reader_waits_while_the_file_is_replaced(tmp_path, monkeypatch):
    """Taken for missing, its content would be lost with the next write."""
    path = tmp_path / "x"
    write_json(path, ["kept"])
    real, tries = Path.open, []

    def refused_twice(self, *args, **kwargs):
        tries.append(self)
        if len(tries) < 3:
            raise PermissionError("being replaced")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refused_twice)
    assert read_json(path) == ["kept"]


def test_a_file_whose_bytes_are_locked_is_waited_for_and_told(tmp_path, monkeypatch):
    """It opens, and only the reading is refused."""
    path = tmp_path / "x.json"
    write_json(path, ["kept"])
    real, refusals = Path.open, 0

    class Locked:
        def __init__(self, file):
            self.file = file

        def __enter__(self):
            return self

        def __exit__(self, *_error):
            self.file.close()

        def read(self):
            nonlocal refusals
            if refusals:
                refusals -= 1
                raise PermissionError(13, "Permission denied")
            return self.file.read()

    monkeypatch.setattr(Path, "open", lambda *args, **kw: Locked(real(*args, **kw)))
    monkeypatch.setattr(atomic.time, "sleep", lambda _seconds: None)
    if os.name == "nt":
        refusals = 2
        assert read_json(path) == ["kept"]
    monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
    seen = []
    for refusals in (1, 0):
        with reading() as this:
            seen.append((read_json(path), this.again_at < math.inf))
    assert seen == [(None, True), (["kept"], False)]


def test_a_file_is_deleted_once_its_writer_lets_go(tmp_path):
    held = tmp_path / "out.log"
    writer = held.open("wb")
    letting_go = threading.Timer(0.05, writer.close)
    letting_go.start()
    remove_file(held)
    letting_go.join()
    assert not held.exists()
    remove_file(held)


def test_read_json_of_missing_and_broken_files(tmp_path):
    (tmp_path / "broken").write_text("{", encoding="utf-8")
    assert read_json(tmp_path / "missing") is None
    assert read_json(tmp_path / "broken") is None


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_keep_access_keeps_the_permission_bits(tmp_path):
    path = tmp_path / "x"
    path.write_bytes(b"old")
    path.chmod(0o640)
    write_atomic(path, b"new", keep_access=True)
    assert path.read_bytes() == b"new"
    assert path.stat().st_mode & 0o777 == 0o640


@pytest.mark.skipif(os.name != "nt", reason="Windows access lists")
def test_keep_access_keeps_the_access_list(tmp_path):
    path = tmp_path / "x"
    path.write_bytes(b"old")
    everyone = "*S-1-1-0:(R)"
    subprocess.run(
        ["icacls", path, "/grant", everyone], check=True, capture_output=True
    )

    def rules():
        shown = subprocess.run(["icacls", path], check=True, capture_output=True)
        return shown.stdout

    before = rules()
    write_atomic(path, b"new", keep_access=True)
    assert path.read_bytes() == b"new"
    assert rules() == before
    write_atomic(path, b"newer")
    assert rules() != before


@pytest.mark.skipif(os.name != "nt", reason="a rename has no gap elsewhere")
def test_a_saved_file_is_never_missing(tmp_path):
    """A creature that loads its config at that moment would say it has none."""
    path = tmp_path / "config.yaml"
    path.write_bytes(b"0")
    saved, missing = threading.Event(), []

    def look():
        while not saved.is_set():
            if not os.path.lexists(path):
                missing.append(1)
            # On some drives a look opens the file, and nothing is saved over an open one.
            time.sleep(0.0001)

    looking = threading.Thread(target=look)
    looking.start()
    for number in range(300):
        write_atomic(path, str(number).encode(), keep_access=True)
    saved.set()
    looking.join()
    assert not missing
