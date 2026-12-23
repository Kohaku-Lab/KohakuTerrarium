"""What another program does with a file, for tests of files that are in use here."""

import subprocess
import sys
from pathlib import Path

COUNT = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
print(db.execute("SELECT count(*) FROM events").fetchone()[0])
db.close()
"""


def run_elsewhere(code: str, *args: str | Path) -> str:
    """Run Python ``code`` in a process of its own; return what it prints."""
    command = [sys.executable, "-c", code, *map(str, args)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def events_on_disk(path: str | Path) -> int:
    """How many events of a session another program finds; it opens the file to write."""
    return int(run_elsewhere(COUNT, path))
