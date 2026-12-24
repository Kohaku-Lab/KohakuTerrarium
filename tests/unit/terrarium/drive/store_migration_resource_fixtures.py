"""Session files from before Drives had a file of their own, and such files."""

import sqlite3

from kohakuterrarium.session.occupancy.gate import REASON_OK, try_fast
from kohakuterrarium.terrarium.drive.store.migration import (
    DRIVE_SCHEMA_VERSION,
    _SCHEMA,
)

_REAL_CONNECT = sqlite3.connect


def legacy_db(
    tmp_path,
    name: str = "legacy.kohakutr",
    *,
    drive_count: int = 2,
    audit_count: int = 1,
) -> str:
    path = tmp_path / name
    conn = _REAL_CONNECT(path)
    conn.execute("CREATE TABLE drives (drive_id TEXT PRIMARY KEY, blob TEXT NOT NULL)")
    conn.execute(
        "CREATE TABLE drive_audit ("
        "seq INTEGER PRIMARY KEY AUTOINCREMENT, "
        "drive_id TEXT NOT NULL, blob TEXT NOT NULL)"
    )
    conn.execute("CREATE TABLE meta (k TEXT)")
    for index in range(drive_count):
        conn.execute(
            "INSERT INTO drives VALUES (?, ?)",
            (f"d{index}", f'{{"title":"t{index}"}}'),
        )
    for index in range(audit_count):
        conn.execute(
            "INSERT INTO drive_audit(drive_id, blob) VALUES (?, ?)",
            ("d0", f'{{"seq":{index}}}'),
        )
    conn.commit()
    conn.close()
    return str(path)


def empty_session(tmp_path, name: str = "empty.kohakutr") -> str:
    path = tmp_path / name
    conn = _REAL_CONNECT(path)
    conn.execute("CREATE TABLE meta (k TEXT)")
    conn.commit()
    conn.close()
    return str(path)


def complete_sidecar(session_path: str) -> str:
    sidecar = session_path + ".drives"
    conn = _REAL_CONNECT(sidecar)
    conn.executescript(_SCHEMA)
    conn.execute(
        "INSERT INTO drive_meta(key, value) VALUES('schema_version', ?)",
        (str(DRIVE_SCHEMA_VERSION),),
    )
    conn.commit()
    conn.close()
    return sidecar


def sidecar(session_path: str) -> str:
    return session_path + ".drives"


def counts(path: str, table: str) -> list[tuple]:
    conn = _REAL_CONNECT(path)
    try:
        return list(conn.execute(f"SELECT * FROM {table} ORDER BY 1"))
    finally:
        conn.close()


def assert_idle(path) -> None:
    admitted = try_fast(path, eligible=True)
    assert admitted.reason == REASON_OK
    assert admitted.lease is not None
    admitted.lease.finish(source_released=True)
