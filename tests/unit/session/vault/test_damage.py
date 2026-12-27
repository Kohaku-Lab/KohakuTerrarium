"""What counts as damage of a file; anything else must not cost a row."""

import os
import sqlite3
from contextlib import closing

import pytest
from kohakuvault import KohakuVaultError
from kohakuvault.errors import DatabaseBusy, IoError, NotFound

from kohakuterrarium.session.vault.apart.process import program
from kohakuterrarium.session.vault.lenient import is_damage


@pytest.mark.parametrize(
    ("error", "damaged"),
    [
        (KohakuVaultError("SQLite error: database disk image is malformed"), True),
        (KohakuVaultError("SQLite error: file is not a database"), True),
        (KohakuVaultError("unknown header of a value"), True),
        (KohakuVaultError("SQLite error: no such table: meta"), False),
        (KohakuVaultError("SQLite error: database or disk is full"), False),
        (DatabaseBusy("database is locked"), False),
        (IoError("disk I/O error"), False),
        (NotFound("key"), False),
        (OSError("malformed"), False),
    ],
    ids=str,
)
def test_only_what_the_file_holds_is_damage(error, damaged):
    """A row that is taken for damaged is left out for good by the next conversion."""
    assert is_damage(error) is damaged


@pytest.mark.parametrize(
    ("error", "damaged"),
    [
        (sqlite3.DatabaseError("database disk image is malformed"), True),
        (sqlite3.DatabaseError("file is not a database"), True),
        (sqlite3.OperationalError("database is locked"), False),
        (OSError("malformed"), False),
    ],
    ids=str,
)
def test_damage_is_known_by_its_words_where_python_gives_no_number(error, damaged):
    assert program.is_corruption(error) is damaged


def test_a_value_that_is_no_text_costs_only_its_own_row(tmp_path):
    source, target = tmp_path / "s.db", tmp_path / "saved.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("CREATE TABLE t (key BLOB PRIMARY KEY NOT NULL, value BLOB)")
        db.executemany("INSERT INTO t VALUES (?, ?)", [(b"a", b"1"), (b"c", b"3")])
        db.execute("INSERT INTO t VALUES (?, CAST(x'FFFE' AS TEXT))", (b"b",))
    assert program.Work(1.0).salvage(str(source), str(target), ["t"], 4096) == 2
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT key FROM t").fetchall() == [(b"a",), (b"c",)]


@pytest.mark.parametrize("missing", [0, 100])
def test_only_what_is_cut_off_is_lost(tmp_path, missing):
    """SQLite reads zeros for the missing end of a page. A row may also end in some."""
    source, target = tmp_path / "s.db", tmp_path / "saved.db"
    rows = [(b"%03d" % n, b"x" * 200 + bytes(50)) for n in range(40)]
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA page_size = 1024")
        db.execute("CREATE TABLE t (key BLOB PRIMARY KEY NOT NULL, value BLOB)")
        db.executemany("INSERT INTO t VALUES (?, ?)", rows)
        db.commit()
    os.truncate(source, source.stat().st_size - missing)
    count = program.Work(1.0).salvage(str(source), str(target), ["t"], 1024)
    with closing(sqlite3.connect(target)) as db:
        found = db.execute("SELECT * FROM t").fetchall()
    # At most the rows of the last page are gone.
    assert found == rows[:count] and count >= (36 if missing else 40)
    assert count < 40 or not missing
    assert {*tmp_path.iterdir()} == {source, target}


def test_a_row_that_goes_on_past_the_end_is_not_taken_for_whole(tmp_path):
    """An older SQLite, as of Ubuntu 22.04, reads zeros for the pages that are gone."""
    source, target = tmp_path / "s.db", tmp_path / "saved.db"
    rows = [(b"%d" % n, bytes([n + 1]) * 1500 * (n + 1)) for n in range(4)]
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA page_size = 1024")
        db.execute("CREATE TABLE t (key BLOB PRIMARY KEY NOT NULL, value BLOB)")
        db.executemany("INSERT INTO t VALUES (?, ?)", rows)
        db.commit()
    counts = []
    for size in range(source.stat().st_size, 3 * 1024, -1024):
        os.truncate(source, size)
        counts.append(program.Work(1.0).salvage(str(source), str(target), ["t"], 1024))
        with closing(sqlite3.connect(target)) as db:
            assert set(db.execute("SELECT * FROM t")) <= set(rows), size
        target.unlink()
    assert counts[0] == 4 and counts == sorted(counts, reverse=True)
    assert {2, 1} <= {*counts}
