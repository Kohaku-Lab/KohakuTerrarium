"""Drive initialization that is cancelled, or runs beside another one."""

import asyncio
import sqlite3
import threading

import pytest

from kohakuterrarium.terrarium.drive.store.store import SqliteDriveRepository


@pytest.mark.parametrize("retry", [False, True])
async def test_cancelled_open_releases_every_connection(tmp_path, retry):
    path = tmp_path / "cancelled.drives"
    repo = SqliteDriveRepository(path)
    entered = threading.Event()
    release = threading.Event()
    connections = []
    original = repo._open_conn

    def blocked_open():
        entered.set()
        if not release.wait(5):
            raise TimeoutError("open barrier was not released")
        original()
        connections.append(repo._conn)

    repo._open_conn = blocked_open
    opening = asyncio.create_task(repo._ensure_open())
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        opening.cancel()
        with pytest.raises(asyncio.CancelledError):
            await opening
        release.set()
        if retry:
            await repo._ensure_open()
        repo.close_blocking()
        assert connections
        for connection in connections:
            with pytest.raises(sqlite3.ProgrammingError, match="closed"):
                connection.execute("SELECT 1")
        path.replace(tmp_path / "released.drives")
    finally:
        release.set()
        await asyncio.gather(opening, return_exceptions=True)
        repo.close_blocking()
        for connection in connections:
            connection.close()


async def test_two_repositories_may_initialize_one_file_at_once(tmp_path, monkeypatch):
    path = tmp_path / "shared.drives"
    connect = sqlite3.connect

    class Overtaken(sqlite3.Connection):
        """Lets another connection write the version just before this one does."""

        def execute(self, sql, *args):
            if sql.startswith("INSERT") and "drive_meta" in sql:
                other = connect(path, isolation_level=None)
                other.execute(sql, *args)
                other.close()
            return super().execute(sql, *args)

    monkeypatch.setattr(
        sqlite3, "connect", lambda *a, **kw: connect(*a, factory=Overtaken, **kw)
    )
    repo = SqliteDriveRepository(path)
    try:
        assert (await repo.export_rows())["drives"] == []
    finally:
        repo.close_blocking()
    check = connect(path)
    assert check.execute("SELECT COUNT(*) FROM drive_meta").fetchone() == (1,)
    check.close()
