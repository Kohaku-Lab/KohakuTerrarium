"""The live-session list: every server-hosted session that should be running.

One small KVault file, ``<config_dir>/runtime/live.kvault``, separate from
the session files. A row is keyed by the session file's resolved path:

    {path, session_id, session_dir, server, added_at, boot_id, claimed_by, failed,
     coming, starting, crashed}

``session_dir`` is the hosting engine's session directory, which tells boot
which engine (shared or per user) restores it, and ``server`` which server
hosts it when several share one config dir; ``coming`` is the boot that brings
it back at this moment, ``starting`` is set until its start is over (see
``live.starting``) and ``crashed`` is the boot of the node process it ran in, when that
ended while its server went on. Rows are added when a session goes live and removed only
by a user stop / end / delete, so a server shutdown or crash leaves them for the
next boot.

Where a full disk keeps the file from being opened, its rows are in memory until there
is room.
"""

import math
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.session.vault.io import key_text, read_prefix
from kohakuterrarium.session.vault.library import KVault, open_table
from kohakuterrarium.session.vault.pages import PAGE_SIZE, ready_share, shrink_pages
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.computer import opening_database, unreadable_for_room
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.file.share import on_share
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.disk_room import is_full

logger = get_logger(__name__)

_TABLE = "live"
# Seconds between two looks whether a full disk has room again.
_LOOK_SECONDS = 5.0
_lock = threading.RLock()
_open: dict[str, "LiveSessions"] = {}


def path_key(path: str | Path) -> str:
    """The row key for a session file: resolved, case-folded on case-insensitive filesystems."""
    return file_key(path)


def hosted_by_another_server(row: dict) -> bool:
    """Whether ``row`` belongs to a different server sharing this config dir."""
    server = row.get("server")
    return bool(server and run_state.SERVER_KEY and server != run_state.SERVER_KEY)


def port_of(row: dict) -> int | None:
    """The port of the server that ran the session of ``row``, as it was asked for."""
    kind, _, port = str(row.get("server") or "").partition(":")
    return int(port) if kind == "port" and port.isdigit() else None


class LiveSessions:
    """Read and write the live-session rows of one registry file."""

    def __init__(self, file: Path) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        self.file = file
        # The keys that changed in memory, None while the file is open.
        self._unsaved: set[str] | None = None
        self._look_at = 0.0
        # The last time that was given to a row.
        self._told = 0.0
        self._hold: FileHold | None = None
        self._table = self._open()

    def _open(self) -> KVault:
        """The table of the file, or in memory while the disk is full."""
        hold = FileHold(self.file)
        try:
            shrink_pages(self.file)
            ready_share(self.file)
            with opening_database(self.file):
                table = open_table(
                    self.file,
                    _TABLE,
                    page_size=PAGE_SIZE,
                    enable_wal=not on_share(self.file),
                )
                table.enable_auto_pack()
        except Exception as exc:
            hold.close()
            if not unreadable_for_room(exc, self.file.parent):
                raise
            return self._in_memory()
        hold.take()
        self._hold, self._unsaved = hold, None
        return table

    def _in_memory(self) -> KVault:
        table = KVault(":memory:", table=_TABLE)
        table.enable_auto_pack()
        if self.file.exists():
            kept = open_read_table_or_absent(self.file, _TABLE, snapshot=True)
            try:
                for key, row in read_prefix(kept, what="live session row"):
                    table[key] = row
            finally:
                kept.close()
        self._unsaved = set()
        self._look_at = time.monotonic() + _LOOK_SECONDS
        logger.warning("The disk is full: the live sessions are kept in memory")
        return table

    @property
    def _kv(self) -> KVault:
        """The open table; the file again once its disk has room."""
        if self._unsaved is None:
            return self._table
        with _lock:
            if self._unsaved is not None and time.monotonic() >= self._look_at:
                self._look_at = time.monotonic() + _LOOK_SECONDS
                if not is_full(self.file.parent):
                    self._back_to_file()
            return self._table

    def _back_to_file(self) -> None:
        """Open the file and write what changed; memory goes on where that fails."""
        memory, unsaved = self._table, self._unsaved
        try:
            table = self._open()
            if self._unsaved is None:
                for key in unsaved:
                    if (row := memory.get(key)) is None:
                        table.delete(key)
                    else:
                        table[key] = row
                self._table = table
        except Exception as exc:  # noqa: BLE001 - tried again at the next look
            logger.warning("The live sessions are not saved yet", error=str(exc))
        if self._table is memory:
            self._unsaved = unsaved
        else:
            memory.close()

    def _put(self, key: str, row: dict) -> None:
        self._kv[key] = row
        if self._unsaved is not None:
            self._unsaved.add(key)

    def _delete(self, key: str) -> bool:
        gone = self._kv.delete(key)
        if self._unsaved is not None:
            self._unsaved.add(key)
        return gone

    def add(
        self,
        path: str | Path,
        *,
        session_id: str,
        session_dir: str,
        boot_id: str,
        server: str | None = None,
        starting: dict | None = None,
    ) -> dict:
        key = path_key(path)
        row = {
            "path": str(Path(path).expanduser().resolve(strict=False)),
            "session_id": session_id,
            "session_dir": str(session_dir or ""),
            "server": server,
            "added_at": self._now(),
            "boot_id": boot_id,
            "claimed_by": None,
            "failed": None,
            "coming": None,
            "starting": starting,
            "crashed": None,
        }
        with _lock:
            prev = self._kv.get(key)
            if isinstance(prev, dict):
                # A restore re-tracks its row: keep who restored it.
                row["added_at"] = prev.get("added_at", row["added_at"])
                row["claimed_by"] = prev.get("claimed_by")
                row["coming"] = prev.get("coming")
                if prev.get("boot_id") == boot_id:
                    row["starting"] = starting or prev.get("starting")
            self._put(key, row)
        return row

    def _now(self) -> float:
        """The time, later at each call: a clock may stand still between two."""
        with _lock:
            self._told = max(time.time(), math.nextafter(self._told, math.inf))
            return self._told

    def get(self, path: str | Path) -> dict | None:
        value = self._kv.get(path_key(path))
        return value if isinstance(value, dict) else None

    def update(self, path: str | Path, **fields: Any) -> dict | None:
        key = path_key(path)
        with _lock:
            row = self._kv.get(key)
            if not isinstance(row, dict):
                return None
            row = {**row, **fields}
            self._put(key, row)
        return row

    def move(self, path: str | Path, to: Path) -> None:
        """The file of a session was moved; the node of its new folder has it now."""
        with _lock:
            row = self._kv.get(path_key(path))
            if isinstance(row, dict):
                row = {**row, "path": str(to), "session_dir": str(to.parent)}
                self._put(path_key(to), row)
                self._delete(path_key(path))

    def follow(self, where: Callable[[str], Path | None]) -> None:
        """KT was moved: ``where`` gives the file of a row now, None when it is unchanged.

        Any server may bring these back, since its port may be another one here.
        """
        with _lock:
            for key, row in list(read_prefix(self._kv, what="live session row")):
                if not isinstance(row, dict) or (to := where(row["path"])) is None:
                    continue
                folder = {"path": str(to), "session_dir": str(to.parent)}
                self._delete(key_text(key))
                self._put(path_key(to), {**row, **folder, "server": None})

    def let_go(self, session_dir: str | Path) -> None:
        """Nothing hosts the sessions of ``session_dir`` now; this boot may restore them."""
        here = path_key(session_dir)
        for row in self.rows():
            if hosted_by_another_server(row):
                continue
            if row.get("session_dir") and path_key(row["session_dir"]) == here:
                self.update(row["path"], boot_id=None, claimed_by=None)

    def remove(self, path: str | Path) -> bool:
        key = path_key(path)
        with _lock:
            return self._delete(key)

    def rows(self) -> list[dict]:
        out = [
            value
            for _, value in read_prefix(self._kv, what="live session row")
            if isinstance(value, dict)
        ]
        return sorted(out, key=lambda r: r.get("added_at") or 0)

    def close(self) -> None:
        try:
            if self._hold is not None:
                self._hold.release()
            self._table.close()
            if self._hold is not None:
                self._hold.close()
        except Exception:  # noqa: BLE001 - closing is best effort
            logger.debug("live registry close failed", exc_info=True)


def registry_file() -> Path:
    return config_dir() / "runtime" / "live.kvault"


def live_sessions() -> LiveSessions:
    """The process-wide handle for the current config dir's registry file."""
    file = registry_file()
    key = path_key(file)
    with _lock:
        handle = _open.get(key)
        if handle is None:
            handle = LiveSessions(file)
            _open[key] = handle
    return handle


def close_all() -> None:
    """Close every open registry handle (tests switch config dirs)."""
    with _lock:
        handles = list(_open.values())
        _open.clear()
    for handle in handles:
        handle.close()
