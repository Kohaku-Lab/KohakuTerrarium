"""KohakuVault and Python carry an SQLite each, and both read a running session's file.

In one process on Linux neither sees the other's locks. A small preloaded library stops
a program at the step where that matters; the program is a child, for it may die there.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_SOURCE = Path(__file__).parents[2] / "helpers" / "sessions" / "held_step.c"

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("cc") is None,
    reason="stops a step with a preloaded library",
)

_START = """
import os, sqlite3, sys, threading, time
from pathlib import Path
from kohakuterrarium.session.migrations.v4.copying import copy_database
from kohakuterrarium.session.repair.check import is_sound
from kohakuterrarium.session.store import SessionStore

at, go = Path(os.environ["HELD_AT"]), Path(os.environ["HELD_GO"])
path, copy = Path("s.kohakutr.v4"), Path("copy.db")
go.touch()
store = SessionStore(path)

def add(count, size=10):
    for _ in range(count):
        store.append_event("a", "user_message", {"content": os.urandom(size).hex()})
    store.flush()

def begin(act):
    thread = threading.Thread(target=act)
    go.unlink()
    thread.start()
    while thread.is_alive() and not at.exists():
        time.sleep(0.01)
    return thread

def end(thread):
    go.touch()
    thread.join()

def look_with_a_plugin():
    db = sqlite3.connect(path)
    db.execute("SELECT count(*) FROM events").fetchone()
    db.close()
"""

_LOOK = """
add(20)
looking = begin({act})
add(1)
store.close()
end(looking)
again = SessionStore(path)
print(len(list(again.get_events("a"))), is_sound(path))
again.close()
"""

_COPY = """
add(300, 2000)
store.checkpoint()
add(300, 2000)
copying = begin(lambda: copy_database(path, copy))
print(at.exists())
for _ in range(4):
    store.checkpoint()
    add(200, 4000)
end(copying)
store.close()
db = sqlite3.connect(copy)
print(db.execute("PRAGMA quick_check(1)").fetchone()[0])
print(db.execute("SELECT count(*) FROM events").fetchone()[0])
"""


@pytest.fixture
def run(tmp_path):
    library = tmp_path / "held.so"
    make = ["cc", "-shared", "-fPIC", "-o", library, _SOURCE, "-ldl"]
    subprocess.run(make, check=True)

    def run(program: str, **more: str) -> list[str]:
        held = {"HELD_AT": str(tmp_path / "at"), "HELD_GO": str(tmp_path / "go")}
        env = {**os.environ, **held, **more, "LD_PRELOAD": str(library)}
        done = subprocess.run(
            [sys.executable, "-c", _START + program],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout.split()

    return run


@pytest.mark.parametrize("act", ["lambda: is_sound(path)", "look_with_a_plugin"])
def test_a_look_at_a_running_session_does_not_end_the_program(run, act):
    assert run(_LOOK.format(act=act)) == ["21", "True"]


def test_a_copy_of_a_session_that_is_written_to_is_whole(run):
    assert run(_COPY, HELD_WRITE="copy.db") == ["True", "ok", "600"]
