"""Reading a database file by hand leaves the locks of whoever has it open here."""

import os
import subprocess
import sys
from contextlib import suppress

import pytest

from kohakuterrarium.utils.file.beside import read_start, using

fcntl = pytest.importorskip("fcntl", reason="locks belong to handles on Windows")

_ASK = """
import fcntl, sys
with open(sys.argv[1], "r+b") as file:
    try:
        fcntl.lockf(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("locked")
"""


def _locked_for_others(path):
    command = [sys.executable, "-c", _ASK, str(path)]
    return subprocess.run(command, capture_output=True, text=True).stdout == "locked\n"


def _handles_on(path):
    """The handles of this process on the file; others come and go meanwhile."""
    found = []
    for name in os.listdir("/dev/fd"):
        with suppress(OSError):
            if os.path.samestat(os.fstat(int(name)), os.stat(path)):
                found.append(int(name))
    return found


def test_a_read_beside_an_open_database_leaves_its_locks(tmp_path):
    path = tmp_path / "used.db"
    path.write_bytes(b"SQLite format 3\0")
    with using(path):
        library = os.open(path, os.O_RDWR)
        fcntl.lockf(library, fcntl.LOCK_SH)
        with using(path):
            assert read_start(path, 6) == read_start(path, 6) == b"SQLite"
        assert len(_handles_on(path)) == 2
        assert _locked_for_others(path)
        os.close(library)
    assert not _locked_for_others(path)
    assert not _handles_on(path)
