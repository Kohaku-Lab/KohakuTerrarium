"""Open session tables read-only without touching the session file family."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.session.vault.library import KVault
from kohakuterrarium.utils.file.beside import read_start
from kohakuterrarium.utils.file.computer import unreadable_for_room
from kohakuterrarium.utils.file.share import on_share
from kohakuterrarium.utils.platform.disk_room import is_open_now, still_uri

_MISSING_TABLE = "no such table"
# Where the header of an SQLite file tells how it is written, and the byte for a log.
_WRITTEN_AT, _BY_WAL = 18, b"\x02"


class AbsentTable:
    """Read-only stand-in for a table the session file does not contain."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._closed = False

    def get(self, key: Any, default: Any = None) -> Any:
        return default

    def __getitem__(self, key: Any) -> Any:
        raise KeyError(key)

    def __contains__(self, key: Any) -> bool:
        return False

    def __len__(self) -> int:
        return 0

    def keys(self, prefix: Any = None, limit: int | None = None, **_: Any) -> Iterator:
        return iter(())

    def items(self, prefix: Any = None, limit: int | None = None, **_: Any) -> Iterator:
        return iter(())

    def values(
        self, prefix: Any = None, limit: int | None = None, **_: Any
    ) -> Iterator:
        return iter(())

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        return [default] * len(keys)

    def flush_cache(self) -> int:
        return 0

    def checkpoint(self) -> None:
        return None

    def enable_auto_pack(self, use_pickle: bool = True) -> None:
        return None

    def close(self) -> None:
        self._closed = True

    def _reject(self, *args: Any, **kwargs: Any) -> None:
        raise PermissionError(f"session table {self.name!r} is read-only and absent")

    put = __setitem__ = __delitem__ = put_many = delete = pop = _reject
    setdefault = update = clear = enable_cache = _reject


class OpenedOnUse:
    """Stand-in for a table that ``open_table`` opens at the first use."""

    def __init__(self, open_table: Callable[[], Any]) -> None:
        self._open_table = open_table
        self._table: Any = None

    def __getattr__(self, name: str) -> Any:
        if self._table is None:
            self._table = self._open_table()
        return getattr(self._table, name)


def wal_path(path: Path) -> Path:
    """The ``-wal`` sidecar of a session file."""
    return Path(f"{path}-wal")


def read_uri(path: Path, snapshot: bool = True) -> str:
    """Names ``path`` so that no table opened by it writes to it.

    Tables that are to be made by opening them cannot be opened so. ``snapshot`` is
    as in :func:`open_read_table`.
    """
    if is_snapshot_target(path, snapshot):
        return still_uri(path)
    return f"{path.absolute().as_uri()}?mode=ro"


def has_wal(path: str | Path) -> bool:
    """Whether the database is written with a write-ahead log; False when absent."""
    try:
        return read_start(path, _WRITTEN_AT + 1)[_WRITTEN_AT:] == _BY_WAL
    except FileNotFoundError:
        return False


def is_snapshot_target(path: Path, snapshot: bool) -> bool:
    """Whether a read of ``path`` opens immutable rather than shared with a writer.

    Without a write-ahead log, as on a share, nothing tells that somebody writes.
    """
    if not snapshot or is_open_now(path):
        return False
    return not on_share(path) or has_wal(path)


def uri_for_full_disk(error: BaseException, path: Path) -> str:
    """Names ``path`` so that it opens although its disk is full.

    Empty when that is not what ``error`` says, or somebody has the file open.
    """
    if is_open_now(path) or not unreadable_for_room(error, path.parent):
        return ""
    return still_uri(path)


def open_read_table(
    path: Path, table: str, *, snapshot: bool, **options: Any
) -> KVault | None:
    """Open ``table`` read-only with auto-pack; ``None`` when the table is absent.

    ``snapshot`` reads of a file that nobody has open open it immutable: no sidecars,
    but a writer that starts afterwards is not observed, so they suit
    request-scoped reads only. Otherwise the open shares the WAL and sees every
    committed row; on a checkpointed file it leaves ``-wal``/``-shm`` behind.
    An ``Exception`` raised here leaves no handle open.
    """
    if is_snapshot_target(path, snapshot):
        target = still_uri(path)
    else:
        target = str(path)
    try:
        vault = KVault(target, table=table, read_only=True, **options)
    except Exception as exc:
        if _MISSING_TABLE in str(exc):
            return None
        still = uri_for_full_disk(exc, path)
        if not still or still == target:
            raise
        return open_read_table(path, table, snapshot=True, **options)
    try:
        vault.enable_auto_pack()
    except Exception:
        vault.close()
        raise
    return vault


def open_read_table_or_absent(
    path: Path, table: str, *, snapshot: bool, **options: Any
) -> Any:
    """``open_read_table``, with an :class:`AbsentTable` for a missing table."""
    vault = open_read_table(path, table, snapshot=snapshot, **options)
    return AbsentTable(table) if vault is None else vault
