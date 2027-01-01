"""KT works on tables that it made itself: a file with others is read into new ones once,
before a session goes on, and no row of it is lost. A file of KT stays as it is."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.session.drives.schema import DRIVE_SCHEMA
from kohakuterrarium.session.repair.check import has_tables_of_others
from kohakuterrarium.session.repair.mend import mend_if_broken
from kohakuterrarium.session.resume.open import open_store_with_migration
from kohakuterrarium.session.store import SessionStore
from tests.helpers.sessions.session_formats import store_whole

_PLAIN = "key BLOB PRIMARY KEY NOT NULL, value BLOB NOT NULL"


def _again(columns: str, then: str = "") -> str:
    return (
        "ALTER TABLE state RENAME TO was;"
        f"CREATE TABLE state ({columns});"
        "INSERT INTO state (key, value) SELECT key, value FROM was;"
        f"DROP TABLE was;{then}"
    )


OTHERS = {
    "a trigger": "CREATE TRIGGER t AFTER UPDATE ON state BEGIN SELECT 1; END;",
    "a trigger on another table": (
        "CREATE TABLE x (a); CREATE TRIGGER t AFTER INSERT ON x BEGIN SELECT 1; END;"
    ),
    "a view": "CREATE VIEW seen AS SELECT * FROM state;",
    "a generated column": _again(f"{_PLAIN}, more AS (length(value))"),
    "a default": _again(f"{_PLAIN}, more TEXT DEFAULT 'x'"),
    "a check": _again(f"{_PLAIN}, CHECK (length(key) > 0)"),
    "a conflict clause": _again(
        "key BLOB PRIMARY KEY NOT NULL ON CONFLICT IGNORE, value BLOB NOT NULL"
    ),
    "an order of its own": _again(
        "key BLOB COLLATE NOCASE PRIMARY KEY NOT NULL, value BLOB NOT NULL"
    ),
    "an index": "CREATE INDEX i ON state (key);",
    "an index of an expression": "CREATE INDEX i ON state (length(value));",
    "no row numbers": _again(_PLAIN).replace(");INSERT", ") WITHOUT ROWID;INSERT"),
    "another spelling": "ALTER TABLE state RENAME TO s; ALTER TABLE s RENAME TO State;",
    "a schema written by hand": (
        "PRAGMA writable_schema = ON;"
        "UPDATE sqlite_master SET sql = replace(sql, 'value BLOB NOT NULL',"
        " 'value BLOB NOT NULL DEFAULT 1') WHERE name = 'state';"
    ),
}


@pytest.fixture
def session(tmp_path) -> Path:
    path = tmp_path / "eve.kohakutr.v4"
    with closing(SessionStore(path)) as store:
        store.init_meta("g", "agent", "", str(tmp_path), ["eve"])
        for number in range(300):
            store.append_event("eve", "user_input", {"content": f"Hi {number}"})
        store.state["eve:word"] = ["free", ""]
    return path


def _change(path: Path, script: str) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.executescript(script)


def _rows(path: Path, table: str) -> list:
    with closing(sqlite3.connect(path)) as db:
        return sorted(db.execute(f"SELECT * FROM {table}"), key=repr)


def _schema(path: Path) -> set:
    with closing(sqlite3.connect(path)) as db:
        return set(db.execute("SELECT type, name FROM sqlite_master"))


@pytest.mark.parametrize("script", OTHERS.values(), ids=OTHERS)
def test_a_session_with_other_tables_is_read_into_those_of_kt(session, script):
    own, events = _schema(session), _rows(session, "events")
    state = _rows(session, "state")
    _change(session, script)
    assert has_tables_of_others(session)
    assert mend_if_broken(session, thorough=True)
    assert _schema(session) == own
    assert (_rows(session, "events"), _rows(session, "state")) == (events, state)
    with closing(SessionStore(session)) as store:
        assert store.state["eve:word"] == ["free", ""]
        assert store.global_max_event_id == 300
    assert not mend_if_broken(session, thorough=True)


def test_text_of_another_kind_and_endless_rows_are_no_rows(tmp_path, session):
    """SQLite fixes how a new file writes text, and a view can go on for ever."""
    other = tmp_path / "other.kohakutr.v4"
    rows = {name: _rows(session, name) for name in ("meta", "events")}
    with closing(sqlite3.connect(other)) as db:
        db.execute("PRAGMA encoding = 'UTF-16le'")
        for name, found in rows.items():
            db.execute(f"CREATE TABLE {name} ({_PLAIN})")
            db.executemany(f"INSERT INTO {name} VALUES (?, ?)", found)
        db.execute(
            "CREATE VIEW state AS WITH RECURSIVE n(key, value) AS "
            "(SELECT 1, 1 UNION ALL SELECT key + 1, 1 FROM n) SELECT * FROM n"
        )
        db.commit()
    assert mend_if_broken(other, thorough=True)
    assert {name: _rows(other, name) for name in rows} == rows
    assert _rows(other, "state") == []


@pytest.mark.parametrize("version", [2, 3, 4])
def test_a_file_of_kt_stays_as_it_is(tmp_path, session, version):
    if version < 4:
        store_whole(session, version)
    with closing(SessionStore(session)) as store:
        store.flush()
    drives = Path(f"{session}.drives")
    # An index of an earlier KT, with the vectors that somebody paid for.
    _change(session, "CREATE VIRTUAL TABLE fts USING fts5(content);")
    _change(session, "CREATE TABLE fts_values (id INTEGER PRIMARY KEY, value BLOB);")
    _change(drives, DRIVE_SCHEMA)
    before = session.read_bytes(), drives.read_bytes()
    assert not mend_if_broken(session, thorough=True)
    assert (session.read_bytes(), drives.read_bytes()) == before


@pytest.mark.parametrize(
    "script",
    [
        "CREATE TRIGGER t AFTER UPDATE ON drives BEGIN"
        " UPDATE drives SET blob = old.blob WHERE drive_id = old.drive_id; END;",
        "CREATE VIEW seen AS SELECT * FROM drives;",
        "ALTER TABLE drives ADD COLUMN more TEXT DEFAULT 'x';",
        "CREATE INDEX i ON drives (length(blob));",
        "DROP INDEX ix_audit_drive; CREATE INDEX ix_audit_drive ON drive_audit(blob);",
    ],
    ids=["trigger", "view", "column", "expression", "another index"],
)
def test_drives_with_other_tables_are_read_into_those_of_kt(session, script):
    drives = Path(f"{session}.drives")
    _change(
        drives,
        f"{DRIVE_SCHEMA}INSERT INTO drives VALUES ('d1', '{{}}');"
        "INSERT INTO drive_meta VALUES ('schema_version', '1');"
        "INSERT INTO drive_audit (drive_id, blob) VALUES ('d1', 'a');",
    )
    own, kept = _schema(drives), _rows(drives, "drive_audit")
    _change(drives, script)
    before = session.read_bytes()
    assert not mend_if_broken(session, thorough=True)
    assert session.read_bytes() == before
    assert _schema(drives) == own
    assert _rows(drives, "drives") == [("d1", "{}")]
    assert _rows(drives, "drive_meta") == [("schema_version", "1")]
    assert _rows(drives, "drive_audit") == kept
    _change(drives, "UPDATE drives SET blob = 'new'")
    assert _rows(drives, "drives") == [("d1", "new")]


def test_drives_that_lie_beside_the_new_name_before_a_conversion(session):
    store_whole(session, 3)
    older = session.rename(session.with_name("old.kohakutr.v3"))
    drives = older.with_name("old.kohakutr-v4.drives")
    _change(drives, f"{DRIVE_SCHEMA}CREATE VIEW seen AS SELECT * FROM drives;")
    with closing(open_store_with_migration(older, writer_lock=True)) as store:
        assert Path(store.path).name == "old.kohakutr-v4"
    assert ("view", "seen") not in _schema(drives)


def test_an_index_that_has_another_row_than_its_table(session):
    """SQLite finds a row by the index, and every row by the table."""
    with closing(sqlite3.connect(session, isolation_level=None)) as db:
        [(index,)] = db.execute(
            "SELECT rootpage FROM sqlite_master WHERE name = 'sqlite_autoindex_state_1'"
        )
        db.executescript(
            f"CREATE TABLE s ({_PLAIN}); INSERT INTO s SELECT key, value FROM state;"
            "UPDATE s SET key = x'00' WHERE key = (SELECT max(key) FROM s);"
            "PRAGMA writable_schema = ON;"
            "UPDATE sqlite_master SET rootpage = (SELECT rootpage FROM sqlite_master"
            " WHERE name = 'sqlite_autoindex_s_1') WHERE rootpage = "
            f"{index}; DELETE FROM sqlite_master WHERE tbl_name = 's';"
        )
    assert mend_if_broken(session, thorough=True)
    with closing(sqlite3.connect(session)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        found = db.execute("SELECT key FROM state WHERE key = CAST('eve:word' AS BLOB)")
        assert found.fetchall() == [(b"eve:word",)]
