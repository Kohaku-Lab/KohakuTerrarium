"""What the process that reads session files tells when it cannot do its work."""

import os
import sqlite3

import pytest

from kohakuterrarium.session.vault.apart import process


def test_an_error_of_the_database_arrives_as_that_error(tmp_path):
    path = tmp_path / "broken.db"
    path.write_bytes(b"not a database" * 100)
    with pytest.raises(sqlite3.DatabaseError) as raised:
        process.run_apart("read", path, [("SELECT name FROM sqlite_master",)], False)
    assert raised.value.sqlite_errorcode == sqlite3.SQLITE_NOTADB


@pytest.mark.skipif(os.name == "nt", reason="done in this process on Windows")
def test_a_reader_that_dies_is_an_error_of_the_database(tmp_path, monkeypatch):
    dies = tmp_path / "dies.py"
    dies.write_text("import os, sys\nsys.stdin.buffer.read(1)\nos.abort()\n")
    monkeypatch.setattr(process.program, "__file__", str(dies))
    with pytest.raises(sqlite3.OperationalError, match="exit code"):
        process.run_apart("read", tmp_path / "s.db", [("SELECT 1",)], False)
