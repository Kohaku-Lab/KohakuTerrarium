"""Session files for the tests of their store."""

import sqlite3
from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def open_store(tmp_path):
    """Open a session file of the test's folder; each one is closed in the end."""
    opened = []

    def open_store(name="s.kohakutr", **options):
        opened.append(SessionStore(tmp_path / name, **options))
        return opened[-1]

    yield open_store
    for store in reversed(opened):
        store.close()


@pytest.fixture
def store(open_store):
    return open_store()


@pytest.fixture
def damage():
    """Make one row of a closed file unreadable."""

    def damage(path, table, key):
        with closing(sqlite3.connect(path)) as db, db:
            changed = db.execute(
                f"UPDATE {table} SET value = x'894B0101' WHERE CAST(key AS TEXT) = ?",
                (key,),
            )
            assert changed.rowcount == 1

    return damage
