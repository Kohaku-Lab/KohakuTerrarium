"""Own SQLite connections and migration state for authentication data.

Each caller receives a distinct connection so transaction ownership stays local.
Every connection enables foreign keys and WAL because those guarantees are not
fully inherited from prior opens. ``KT_AUTH_DB`` overrides the default config path.
While the disk is full the accounts are only read.
"""

import os
import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

from kohakuterrarium.api.auth.migrations import is_current, run_migrations
from kohakuterrarium.errors import ComputerRefusedError
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.computer import opening_database
from kohakuterrarium.utils.file.private import ensure_private_file, restrict_to_owner
from kohakuterrarium.utils.file.share import journal_mode
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.disk_room import (
    StillConnection,
    connect_still,
    is_full,
)

logger = get_logger(__name__)

# What the connections of this module have in common. Handing one to another thread is
# permitted, but each request retains its own, so transactions are never shared across
# concurrent request work; handlers delimit them explicitly.
_OPTIONS = {"check_same_thread": False, "isolation_level": None}


def auth_db_path() -> Path:
    """Resolve the live auth database path with ``KT_AUTH_DB`` precedence."""
    explicit = os.environ.get("KT_AUTH_DB")
    if explicit:
        return Path(explicit)
    return config_dir() / "auth.db"


def open_connection(path: Path | None = None) -> sqlite3.Connection:
    """Open a caller-owned connection with foreign keys, WAL, and named rows.

    While the disk is full it may be one that only reads, a :class:`StillConnection`.
    """
    target = path or auth_db_path()
    if (copy := _copy_of(target)) is not None:
        return copy.open()
    try:
        return _open(target)
    except (OSError, sqlite3.OperationalError):
        if not is_full(target.parent):
            raise
        conn = connect_still(target, **_OPTIONS)
        conn.row_factory = sqlite3.Row
        return conn


def _open(target: Path) -> sqlite3.Connection:
    target.parent.mkdir(parents=True, exist_ok=True)
    ensure_private_file(target)
    for suffix in ("-wal", "-shm"):
        restrict_to_owner(target.with_name(target.name + suffix))
    conn = sqlite3.connect(target, **_OPTIONS)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(f"PRAGMA journal_mode = {journal_mode(target)}")
    except sqlite3.Error:
        conn.close()
        raise
    return conn


@contextmanager
def connection(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Close a caller-owned connection without masking an active handler error."""
    conn = open_connection(path)
    try:
        yield conn
    finally:
        try:
            conn.close()
        except Exception:  # pragma: no cover - defensive
            logger.warning("auth.db: connection close raised", exc_info=True)


# Migrations run at most once per resolved database path in each process.

_migration_lock = threading.RLock()
_migrated_paths: set[str] = set()


class _Copy:
    """A migrated copy in memory of a database that lacks a migration on a full disk."""

    def __init__(self, target: Path) -> None:
        self._path = str(target.resolve())
        self._uri = f"file:kt-auth-{id(self)}?mode=memory&cache=shared"
        # The copy lasts as long as this connection.
        self._kept = sqlite3.connect(self._uri, uri=True, **_OPTIONS)
        if target.exists():
            with closing(connect_still(target)) as source:
                source.backup(self._kept)
        run_migrations(self._kept)

    def open(self) -> StillConnection:
        conn = sqlite3.connect(self._uri, uri=True, factory=StillConnection, **_OPTIONS)
        conn.stands_for = self._path
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        return conn


_copies: dict[str, _Copy] = {}
# How a file that cannot be opened or written is told.
_REFUSED = (OSError, sqlite3.Error, ComputerRefusedError)


def ensure_migrated(path: Path | None = None) -> Path:
    """Apply pending migrations once per resolved database path and process.

    On a full disk a copy in memory gets them until there is room.
    """
    target = path or auth_db_path()
    key = str(target.resolve())
    with _migration_lock:
        if key in _migrated_paths or key in _copies:
            return target
        try:
            _migrate_file(target)
        except _REFUSED:
            if not is_full(target.parent):
                raise
            logger.warning("The disk is full: the accounts are only read")
            if not _is_current_file(target):
                _copies[key] = _Copy(target)
                return target
            _migrated_paths.add(key)
    return target


def _is_current_file(target: Path) -> bool:
    if not target.exists():
        return False
    with closing(connect_still(target)) as conn:
        return is_current(conn)


def _copy_of(target: Path) -> _Copy | None:
    """The copy that stands for ``target``; none once the disk took the migrations."""
    key = str(target.resolve())
    if key in _copies:
        with _migration_lock:
            try:
                _migrate_file(target)
            except _REFUSED:
                if not is_full(target.parent):
                    raise
    return _copies.get(key)


def _migrate_file(target: Path) -> None:
    key = str(target.resolve())
    with _migration_lock:
        if key in _migrated_paths:
            return
        with opening_database(target), closing(_open(target)) as conn:
            run_migrations(conn)
        _migrated_paths.add(key)
        _copies.pop(key, None)


def _reset_migration_state_for_tests() -> None:
    """Clear cached migration paths so isolated databases can migrate again."""
    with _migration_lock:
        _migrated_paths.clear()
        _copies.clear()


__all__ = [
    "auth_db_path",
    "connection",
    "ensure_migrated",
    "open_connection",
]
