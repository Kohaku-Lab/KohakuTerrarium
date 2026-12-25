"""The tables of a session file as a store opens them."""

import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.vault.pages import SESSION_PAGE_SIZE, page_size
from tests.helpers.system.other_process import (
    events_on_disk,
    rows_on_disk,
    run_elsewhere,
)


def test_a_new_file_has_the_page_size_of_sessions(store):
    store.meta["k"] = {"packed": True}
    assert store.meta["k"] == {"packed": True}
    assert page_size(Path(store.path)) == SESSION_PAGE_SIZE


FULL = "database or disk is full"
REFUSE = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute(
    "CREATE TRIGGER refused BEFORE INSERT ON events "
    "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END"
)
db.close()
"""
TAKE = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("DROP TRIGGER refused")
db.close()
"""


def test_nothing_is_written_before_the_events_it_refers_to(store):
    """A crash in between would leave a state that names events the file lacks."""
    run_elsewhere(REFUSE, store.path)
    store.append_event("a", "text", {"content": "x"})
    for _ in range(2):
        with pytest.raises(Exception, match="disk is full"):
            store.flush()
        store.save_state("a", turn_count=7)
    before = rows_on_disk(store.path, "state")
    with pytest.raises(Exception, match="disk is full"):
        store.flush()
    assert rows_on_disk(store.path, "state") == before
    assert store.load_turn_count("a") == 7
    run_elsewhere(TAKE, store.path)
    store.flush()
    assert events_on_disk(store.path) == 1
    assert rows_on_disk(store.path, "state") > before


def _damage(path, table):
    """Overwrite the page of ``table`` from which all others are found."""
    with closing(sqlite3.connect(path)) as db:
        (root,) = db.execute(
            "SELECT rootpage FROM sqlite_master WHERE name = ?", (table,)
        ).fetchone()
        (size,) = db.execute("PRAGMA page_size").fetchone()
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    with open(path, "r+b") as file:
        file.seek((root - 1) * size)
        file.write(b"\xee" * size)


def test_a_table_that_takes_nothing_keeps_no_event_from_the_file(tmp_path):
    """SQLite gives up a transaction that meets a damaged page, with all rows in it."""
    path = str(tmp_path / "s.kohakutr")
    with closing(SessionStore(path)) as store:
        store.append_event("a", "text", {"content": "x"})
    _damage(path, "jobs")
    store = SessionStore(path)
    try:
        with store.as_one():
            store.save_job("j", {"name": "bash"})
            store.append_event("a", "text", {"content": "x"})
            store.save_state("a", turn_count=7)
        with pytest.raises(Exception, match="malformed"):
            store.flush()
        assert events_on_disk(path) == 2
        assert store.load_job("j")["name"] == "bash"
    finally:
        store.close()


def test_no_commit_takes_a_part_of_what_is_written_as_one(store):
    """A kill between the two would leave a message that names a run nobody has."""
    with store.as_one():
        store.save_job("j", {"name": "bash"})
        others = threading.Thread(target=_another_agent, args=(store,))
        others.start()
        others.join(20)
        assert events_on_disk(store.path) == 1
        assert rows_on_disk(store.path, "jobs") == 0
        with store.at_once():
            store.state["reserved"] = 5
        assert rows_on_disk(store.path, "state") > 0
        assert rows_on_disk(store.path, "jobs") == 0
        store.append_event("a", "text", {"content": "x"})
    assert events_on_disk(store.path) == 2
    assert rows_on_disk(store.path, "jobs") == 1


def _another_agent(store):
    store.append_event("b", "text", {"content": "y"})
    store.flush()


def test_read_only_open_never_creates_tables(tmp_path):
    path = tmp_path / "s.kohakutr"
    with closing(KVault(str(path), table="meta")) as meta:
        meta.enable_auto_pack()
        meta["k"] = 1
    before = path.read_bytes()
    with closing(SessionStore.open_readonly(path)) as store:
        assert store.meta.get("k") == 1
        for name in set(TABLE_NAMES) - {"meta", "conversation"}:
            assert list(getattr(store, name).keys()) == []
        assert store.load_conversation("a") is None
        assert store.get_events("a") == []
    assert path.read_bytes() == before
