"""Looking at the Drives of a session that is closed."""

import sqlite3
from contextlib import closing
from pathlib import Path

from kohakuterrarium.session.drives.schema import DRIVE_SCHEMA
from kohakuterrarium.terrarium.drive.snapshot.saved import count_drives
from tests.helpers.system.other_process import run_elsewhere

KILLED = """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("PRAGMA cache_size = 1")
db.execute("BEGIN IMMEDIATE")
db.execute("DELETE FROM drives")
db.execute("CREATE TABLE more (blob)")
db.executemany("INSERT INTO more VALUES (?)", [("x" * 4000,)] * 200)
sys.stdout.flush()
os._exit(0)
"""


def test_a_commit_that_a_kill_cut_off_is_not_shown(tmp_path):
    """Fault: on a share, where a journal takes the place of the log, half was shown."""
    session = tmp_path / "talk.kohakutr"
    session.write_bytes(b"")
    drives = Path(f"{session}.drives")
    with closing(sqlite3.connect(drives, isolation_level=None)) as db:
        db.executescript(DRIVE_SCHEMA)
        rows = [(str(number), "x" * 900) for number in range(40)]
        db.executemany("INSERT INTO drives VALUES (?, ?)", rows)
    run_elsewhere(KILLED, drives)
    journal = Path(f"{drives}-journal")
    before = drives.read_bytes(), journal.read_bytes()
    with closing(sqlite3.connect(f"{drives.as_uri()}?immutable=1", uri=True)) as db:
        assert db.execute("SELECT count(*) FROM drives").fetchone() != (40,)

    assert count_drives(session) == 40
    assert (drives.read_bytes(), journal.read_bytes()) == before
