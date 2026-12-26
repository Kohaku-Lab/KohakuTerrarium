"""Coherent, non-mutating snapshots for saved-session Drive viewing.

The canonical session writer lock excludes framework writers. SQLite's backup API
then copies one transactionally consistent view into a private temporary database;
the viewer never opens the saved sidecar as a writable database and never creates
companions beside it. A commit that a kill cut off, as the journal beside a file on a
share tells, is taken back in a copy.
"""

import sqlite3
import tempfile
from pathlib import Path

from kohakuterrarium.terrarium.drive.errors import DriveConflictError, DriveError
from kohakuterrarium.utils.file.beside import read_beside
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.platform.disk_room import is_open_now


class DriveSidecarMissingError(DriveError):
    """Indicate that a saved session has no Drive sidecar."""


class OfflineDriveSnapshot:
    """Own a private SQLite snapshot and its temporary resources."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        tempdir: tempfile.TemporaryDirectory[str],
        writer_lock: FileLock | None = None,
    ) -> None:
        self.connection = connection
        self._tempdir = tempdir
        self._writer_lock = writer_lock

    def close(self) -> None:
        try:
            self.connection.close()
        finally:
            try:
                self._tempdir.cleanup()
            finally:
                if self._writer_lock is not None:
                    self._writer_lock.release()


def _with_journal(sidecar: Path, folder: Path) -> Path:
    """A copy in ``folder`` of a sidecar whose last commit was cut off."""
    copy = folder / "cut-off.db"
    for suffix in ("-journal", ""):
        with open(f"{copy}{suffix}", "wb") as target:
            target.writelines(read_beside(f"{sidecar}{suffix}"))
    return copy


def _open_source(
    sidecar: Path, busy_timeout_ms: int, folder: Path
) -> sqlite3.Connection:
    if not sidecar.is_file():
        raise DriveSidecarMissingError(f"Drive sidecar {str(sidecar)!r} does not exist")
    cut_off = Path(f"{sidecar}-journal").is_file()
    in_use = is_open_now(sidecar)
    if in_use and not Path(f"{sidecar}-shm").is_file():
        raise DriveConflictError(
            f"Drive sidecar {str(sidecar)!r} has a WAL but no readable SHM; "
            "refusing an incomplete offline snapshot"
        )
    mode = "mode=ro" if in_use else "immutable=1"
    try:
        if cut_off:
            sidecar, mode = _with_journal(sidecar, folder), "mode=rw"
        source = sqlite3.connect(
            sidecar.resolve().as_uri() + f"?{mode}",
            uri=True,
            check_same_thread=False,
            isolation_level=None,
        )
        source.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")
        source.execute("PRAGMA query_only = ON")
        return source
    except (OSError, sqlite3.Error) as exc:
        raise DriveConflictError(
            f"Drive sidecar {str(sidecar)!r} is not readable as a stable snapshot: {exc}"
        ) from exc


def _backup_snapshot(
    sidecar: Path, busy_timeout_ms: int
) -> tuple[sqlite3.Connection, tempfile.TemporaryDirectory[str]]:
    tempdir = tempfile.TemporaryDirectory(prefix="kt-drive-snapshot-")
    try:
        source = _open_source(sidecar, busy_timeout_ms, Path(tempdir.name))
    except BaseException:
        tempdir.cleanup()
        raise
    snapshot_path = Path(tempdir.name) / "snapshot.db"
    target: sqlite3.Connection | None = None
    try:
        target = sqlite3.connect(
            snapshot_path,
            check_same_thread=False,
            isolation_level=None,
        )
        target.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")
        source.backup(target)
        target.execute("PRAGMA query_only = ON")
        target.execute("BEGIN")
        target.execute("SELECT count(*) FROM sqlite_master").fetchone()
        target.execute("COMMIT")
        return target, tempdir
    except sqlite3.Error as exc:
        if target is not None:
            target.close()
        tempdir.cleanup()
        raise DriveConflictError(
            f"Drive sidecar {str(sidecar)!r} changed or was busy during snapshot: {exc}"
        ) from exc
    finally:
        source.close()


def open_offline_drive_snapshot(
    session_path: str | Path,
    sidecar_path: str | Path,
    *,
    busy_timeout_ms: int,
) -> OfflineDriveSnapshot:
    """Capture a transactionally consistent offline view of a Drive sidecar."""
    session = Path(session_path)
    sidecar = Path(sidecar_path)
    writer_lock = FileLock(str(session) + ".lock")
    try:
        writer_lock.acquire()
    except FileLockBusy as exc:
        raise DriveConflictError(
            f"Session {str(session)!r} is open by a live writer; offline view refused"
        ) from exc
    try:
        connection, tempdir = _backup_snapshot(sidecar, busy_timeout_ms)
        return OfflineDriveSnapshot(connection, tempdir, writer_lock)
    except BaseException:
        writer_lock.release()
        raise


def open_running_drive_snapshot(
    sidecar_path: str | Path, *, busy_timeout_ms: int
) -> OfflineDriveSnapshot:
    """The same of a sidecar that another process has open and may write to."""
    return OfflineDriveSnapshot(*_backup_snapshot(Path(sidecar_path), busy_timeout_ms))


def count_drives(session_path: str | Path, busy_timeout_ms: int = 1000) -> int:
    """How many Drives of any status a closed session has; 0 without a sidecar."""
    sidecar = Path(f"{session_path}.drives")
    if not sidecar.exists():
        return 0
    snapshot = open_offline_drive_snapshot(
        session_path, sidecar, busy_timeout_ms=busy_timeout_ms
    )
    try:
        row = snapshot.connection.execute("SELECT COUNT(*) FROM drives").fetchone()
        return int(row[0])
    finally:
        snapshot.close()


__all__ = [
    "count_drives",
    "DriveSidecarMissingError",
    "OfflineDriveSnapshot",
    "open_offline_drive_snapshot",
    "open_running_drive_snapshot",
]
