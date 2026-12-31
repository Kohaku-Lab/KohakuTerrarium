"""What the process that reads session files tells when it cannot do its work."""

import os
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.vault.apart import process, starting
from kohakuterrarium.session.vault.apart.branched import branch


@pytest.fixture(autouse=True, params=["a computer", "the app of a phone"])
def where(request, monkeypatch):
    if request.param == "the app of a phone":
        if os.name == "nt":
            pytest.skip("Windows has no copy of a process")
        monkeypatch.setenv("KT_PROFILE", "mobile")
    return request.param


# A reader that is a program of its own sees what lies in the file, not what is in memory.
COUNTS = """
import sqlite3, sys
print(sqlite3.connect(sys.argv[1]).execute("SELECT count(*) FROM kv").fetchone()[0])
"""


def test_a_copy_beside_a_running_session_takes_nothing_from_it(tmp_path):
    path, copy = tmp_path / "s.db", tmp_path / "copy.db"
    vault = KVault(str(path), table="kv")
    vault["before"] = b"1"
    with process.watched(path) as changed:
        process.database_copy(path, copy)
        assert not changed()
        vault["after"] = b"2"
        assert changed()
    counted = [
        subprocess.check_output([sys.executable, "-c", COUNTS, str(file)], text=True)
        for file in (copy, path)
    ]
    assert [int(one) for one in counted] == [1, 2]
    vault.close()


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


@pytest.mark.skipif(os.name == "nt", reason="a phone and a computer with Unix")
def test_a_copy_of_the_process_reads_beside_a_thousand_open_files(tmp_path):
    resource = pytest.importorskip("resource")
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (min(hard, 4096), hard))
    opened = [os.open(os.devnull, os.O_RDONLY) for _ in range(1100)]
    try:
        with branch(0.1) as copy:
            assert copy.poll() is None
    finally:
        for file in opened:
            os.close(file)
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


@pytest.mark.skipif(os.name == "nt", reason="done in this process on Windows")
def test_a_reader_that_dies_is_an_error_of_the_database(tmp_path, monkeypatch):
    dies = tmp_path / "dies.py"
    dies.write_text("import os, sys\nsys.stdin.buffer.read(1)\nos.abort()\n")
    monkeypatch.setattr(process.program, "__file__", str(dies))
    monkeypatch.setattr(process.program, "serve", lambda *_: os.abort())
    with pytest.raises(sqlite3.OperationalError, match="exit code"):
        process.run_apart("read", tmp_path / "s.db", [("SELECT 1",)], False)


@pytest.mark.skipif(os.name == "nt", reason="done in this process on Windows")
@pytest.mark.parametrize("hangs", [1, 100])
def test_a_reader_that_the_system_does_not_start(tmp_path, monkeypatch, where, hangs):
    """Without an end a team that joins or parts would wait for ever, and all after it."""
    if where == "the app of a phone":
        pytest.skip("a copy of the process, which is waited for in its own way")
    begin, let_go = subprocess.Popen, threading.Event()
    asked, late = [], []

    def slow(*args, **options):
        asked.append(args)
        mine = len(asked) <= hangs and let_go.wait(60)
        child = begin(*args, **options)
        if mine:
            late.append(child)
        return child

    monkeypatch.setattr(subprocess, "Popen", slow)
    monkeypatch.setattr(starting, "START_SECONDS", 0.05 if hangs > 1 else 1.0)
    path = tmp_path / "s.db"
    sqlite3.connect(path).close()
    before = set(threading.enumerate())
    try:
        if hangs == 1:
            assert process.run_apart("read", path, [("SELECT 1",)], False) == [[(1,)]]
        else:
            with pytest.raises(sqlite3.OperationalError, match="does not start"):
                process.run_apart("read", path, [("SELECT 1",)], False)
    finally:
        let_go.set()
    for one in set(threading.enumerate()) - before:
        if one.name == "kt-start-apart":
            one.join(30)
    # What starts after all is not left running.
    assert late and all(child.returncode is not None for child in late)


# After a fork the child waits for ever here, as it does for a lock that another
# thread held in that moment.
STUCK_AFTER_A_FORK = """
import ctypes, sys
from kohakuterrarium.session.vault.apart.process import run_apart
libc = ctypes.CDLL(None)
libc.pthread_atfork(None, None, ctypes.cast(libc.pause, ctypes.c_void_p))
print(run_apart("read", sys.argv[1], [("SELECT 1",)], False))
"""


@pytest.mark.skipif(sys.platform != "darwin", reason="only macOS forks for a program")
def test_a_reader_starts_without_a_fork(tmp_path):
    path = tmp_path / "s.db"
    sqlite3.connect(path).close()
    command = [sys.executable, "-c", STUCK_AFTER_A_FORK, str(path)]
    said = subprocess.run(command, capture_output=True, text=True, timeout=50)
    assert said.stdout.strip() == "[[(1,)]]", said.stderr
