"""Session files as their readers meet them: closed, damaged, held by another."""

import sqlite3
import threading
from contextlib import closing, contextmanager

from kohakuterrarium.session.occupancy.gate import GATE, REASON_OK, try_fast
from kohakuterrarium.session.store import SessionStore
from tests.helpers.waiting import wait_until_sync

NESTED = {"items": [None, True, 4.5, "汉字"]}


def fill(store):
    store.init_meta("sess", "agent", "/p", "/w", ["alice"])
    store.meta["nested"] = NESTED
    store.meta["none"] = None
    store.meta["raw"] = b"\x00\xff payload"
    store.append_event("discovered", "user_input", {"content": "new agent"})
    store.append_event("alice:attached:helper:1", "text", {"content": "private"})
    store.append_event("alice", "user_input", {"content": "first"})
    store.append_event("alice", "user_input", {"content": "second"})
    store.save_conversation("alice", [{"role": "user", "content": "second"}])
    store.save_channel_message("team", {"content": "to all"})


def closed_session(path):
    with closing(SessionStore(path)) as store:
        fill(store)
    return path


def family(path):
    """Bytes and time of every file beside ``path``, by name."""
    return {
        p.name: (p.read_bytes(), p.stat().st_mtime_ns)
        for p in path.parent.iterdir()
        if p.is_file()
    }


def damage(path, table, key):
    """Break the header of one stored value."""
    with closing(sqlite3.connect(path)) as db:
        where = f"FROM {table} WHERE CAST(key AS TEXT) = ?"
        value = bytearray(db.execute(f"SELECT value {where}", (key,)).fetchone()[0])
        value[2] ^= 0x7F
        change = f"UPDATE {table} SET value = ? WHERE CAST(key AS TEXT) = ?"
        db.execute(change, (bytes(value), key))
        db.commit()


def assert_idle(path):
    """Nobody holds the file: whoever wants it alone gets it."""
    admitted = try_fast(path, eligible=True)
    assert admitted.reason == REASON_OK
    admitted.lease.finish(source_released=True)


@contextmanager
def waits_for_its_holder(path, read):
    """Hold the file alone while ``read`` asks for it on a thread; yield its results."""
    holder = try_fast(path, eligible=True).lease
    results = []
    worker = threading.Thread(target=lambda: results.append(read()))
    worker.start()
    try:
        wait_until_sync(lambda: GATE.snapshot(path).legacy_pending == 1, timeout=10)
        assert results == []
    finally:
        holder.finish(source_released=True)
        worker.join(10)
    yield results
    assert_idle(path)
