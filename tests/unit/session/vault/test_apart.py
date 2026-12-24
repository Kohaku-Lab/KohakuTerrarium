"""What the process that reads session files tells when it cannot do its work."""

import os
import sqlite3
from contextlib import closing

import pytest

from kohakuterrarium.session.vault.apart import process


def test_an_error_of_the_database_arrives_as_that_error(tmp_path):
    path = tmp_path / "broken.db"
    path.write_bytes(b"not a database" * 100)
    with pytest.raises(sqlite3.DatabaseError) as raised:
        process.run_apart("read", path, [("SELECT name FROM sqlite_master",)], False)
    assert raised.value.sqlite_errorcode == sqlite3.SQLITE_NOTADB


def test_a_damaged_file_gives_no_copy_that_passes_for_whole(tmp_path):
    path = tmp_path / "s.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE t (x UNIQUE)")
        db.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(5000)])
        db.commit()
    with open(path, "r+b") as file:
        file.seek(-4096, os.SEEK_END)
        file.write(b"\xff" * 4096)
    with pytest.raises(sqlite3.DatabaseError) as raised:
        process.database_copy(path, tmp_path / "copy.db")
    assert process.program.is_corruption(raised.value)


def test_a_kept_copy_that_differs_is_an_error(tmp_path, monkeypatch):
    path = tmp_path / "s.db"
    path.write_bytes(b"whole")

    def cut(_source, target):
        with open(target, "wb") as file:
            file.write(b"whol")

    monkeypatch.setattr("shutil.copy2", cut)
    work = process.program.Work(1.0)
    with pytest.raises(OSError, match="not the same"):
        work.copy_files([(str(path), str(tmp_path / "kept.db"))], True)


@pytest.mark.skipif(os.name == "nt", reason="done in this process on Windows")
def test_a_reader_that_dies_is_an_error_of_the_database(tmp_path, monkeypatch):
    dies = tmp_path / "dies.py"
    dies.write_text("import os, sys\nsys.stdin.buffer.read(1)\nos.abort()\n")
    monkeypatch.setattr(process.program, "__file__", str(dies))
    with pytest.raises(sqlite3.OperationalError, match="exit code"):
        process.run_apart("read", tmp_path / "s.db", [("SELECT 1",)], False)
