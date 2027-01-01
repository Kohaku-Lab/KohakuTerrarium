"""SQLite-backed durable Drive repository.

SQLite-backed Drive storage using a dedicated sidecar and worker thread.

Separating Drive data from the session database prevents lock contention, while
serializing calls on one worker preserves connection and transaction ordering.
"""

import asyncio
import json
import sqlite3
from collections.abc import Callable, Hashable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.session.drives.rows import let_go_of, row_key
from kohakuterrarium.session.drives.schema import DRIVE_SCHEMA, DRIVE_SCHEMA_VERSION
from kohakuterrarium.terrarium.drive.errors import (
    DriveConflictError,
    DriveError,
    DriveSchemaVersionError,
    DriveStorageAwayError,
    DriveStorageError,
)
from kohakuterrarium.terrarium.drive.models import (
    DriveAssignment,
    DriveAuditRecord,
    DriveDelivery,
    DriveProgress,
    DriveRecord,
)
from kohakuterrarium.terrarium.drive.repository.repository import (
    DriveDeadLetter,
    DriveOutboxEntry,
    IdempotencyRecord,
    Mutation,
    dead_letter_from_wire,
    dead_letter_to_wire,
    matches_query,
    outbox_from_wire,
    outbox_to_wire,
    parse_dt,
)
from kohakuterrarium.terrarium.drive.repository.base import BaseDriveRepository
from kohakuterrarium.terrarium.drive.requests import DriveQuery, DriveTransitionProposal
from kohakuterrarium.terrarium.drive.snapshot.saved import (
    OfflineDriveSnapshot,
    open_offline_drive_snapshot,
    open_running_drive_snapshot,
)
from kohakuterrarium.terrarium.drive.store.migration import (
    _migrate_same_file_drives,
    _parse_schema_version,
    alone_while_made,
    drive_sidecar_family,
    drive_sidecar_path,
)
from kohakuterrarium.terrarium.drive.wire import (
    pack_drive_assignment,
    pack_drive_audit,
    pack_drive_delivery,
    pack_drive_progress,
    pack_drive_record,
    pack_transition_proposal,
    unpack_drive_assignment,
    unpack_drive_audit,
    unpack_drive_delivery,
    unpack_drive_progress,
    unpack_drive_record,
    unpack_transition_proposal,
)
from kohakuterrarium.utils.file.computer import (
    computer_refusal,
    file_gone,
    is_cut_off,
)
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.file.share import journal_mode
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Saved reads use a short timeout so a live-writer lock fails promptly.
_READONLY_BUSY_TIMEOUT_MS = 1000

# Pruning cascades through Drive-scoped tables but preserves the global ledger.
_DRIVE_PER_DRIVE_TABLES = (
    "drives",
    "drive_assignments",
    "drive_deliveries",
    "drive_progress",
    "drive_audit",
    "drive_outbox",
    "drive_dead_letters",
    "drive_proposals",
)

__all__ = [
    "DRIVE_SCHEMA_VERSION",
    "DriveRepositoryClosedError",
    "SqliteDriveRepository",
    "drive_sidecar_family",
    "drive_sidecar_path",
    "open_drive_repository_readonly",
    "open_session_drive_repository",
    "open_with_new_session",
]


class DriveRepositoryClosedError(DriveError):
    """Raised when an operation targets a closed SQLite Drive repository."""


def _dump(data: dict[str, Any]) -> str:
    return json.dumps(data, separators=(",", ":"))


def _load(text: str) -> dict[str, Any]:
    return json.loads(text)


class _SqliteDriveTransaction:
    """A real ``BEGIN IMMEDIATE`` transaction on the dedicated connection."""

    def __init__(self, repo: "SqliteDriveRepository") -> None:
        self._repo = repo
        self.changed = False
        self.written: set[str] | None = set()

    async def begin(self) -> None:
        await self._repo._ensure_open()
        # Read-only sidecars require a deferred transaction because they cannot lock writes.
        stmt = "BEGIN" if self._repo._read_only else "BEGIN IMMEDIATE"
        try:
            await self._repo._run(lambda c: self._begin_sync(c, stmt))
        except DriveStorageError:
            if self._repo._opened:
                raise
            # The connection was let go, as its file had gone away; it may be back.
            await self._repo._ensure_open()
            await self._repo._run(lambda c: self._begin_sync(c, stmt))

    @staticmethod
    def _begin_sync(conn: sqlite3.Connection, stmt: str) -> None:
        # The connection state is authoritative: a caller cancelled mid-BEGIN
        # leaves a transaction open that no coroutine will ever roll back.
        if conn.in_transaction:
            logger.warning("Drive connection had a stale open transaction; rolled back")
            conn.execute("ROLLBACK")
        conn.execute(stmt)

    async def commit(self) -> None:
        await self._repo._run(lambda c: c.execute("COMMIT"))

    async def rollback(self) -> None:
        await self._repo._run(self._rollback_sync)

    @staticmethod
    def _rollback_sync(conn: sqlite3.Connection | None) -> None:
        # A failed open leaves no connection and therefore nothing to roll back.
        if conn is None:
            return
        try:
            conn.execute("ROLLBACK")
        except sqlite3.OperationalError:
            # A completed or absent transaction has nothing left to roll back.
            if conn.in_transaction:
                raise

    async def apply(self, mutation: Mutation) -> None:
        written = await self._repo._run(lambda c: self._apply_sync(c, mutation))
        self.changed = True
        if mutation.deleted_drives:
            self.written = None
        elif self.written is not None:
            self.written |= written

    @staticmethod
    def _apply_sync(conn: sqlite3.Connection, m: Mutation) -> set[str]:
        """Write a mutation; returns the keys of the rows, but for deleted Drives."""
        written = set()

        def put(table: str, *of: str, **row: Any) -> None:
            """Write a row whose primary key is ``of``, or else a number of its own."""
            marks = ", ".join("?" for _ in row)
            done = conn.execute(
                f"INSERT OR REPLACE INTO {table}({', '.join(row)}) VALUES({marks})",
                tuple(row.values()),
            )
            written.add(row_key(table, *(of or (done.lastrowid,))))

        for r in m.drives:
            blob = _dump(pack_drive_record(r))
            put("drives", r.drive_id, drive_id=r.drive_id, blob=blob)
        for a in m.assignments:
            blob = _dump(pack_drive_assignment(a))
            put("drive_assignments", a.drive_id, drive_id=a.drive_id, blob=blob)
        for d in m.deliveries:
            put(
                "drive_deliveries",
                d.delivery_id,
                delivery_id=d.delivery_id,
                drive_id=d.drive_id,
                blob=_dump(pack_drive_delivery(d)),
            )
        for au in m.audit:
            blob = _dump(pack_drive_audit(au))
            put("drive_audit", drive_id=au.drive_id, blob=blob)
        for p in m.progress:
            blob = _dump(pack_drive_progress(p))
            put("drive_progress", drive_id=p.drive_id, blob=blob)
        for e in m.outbox:
            put(
                "drive_outbox",
                outbox_id=e.outbox_id,
                drive_id=e.drive_id,
                dispatched=int(e.dispatched),
                blob=_dump(outbox_to_wire(e)),
            )
        for dl in m.dead_letters:
            put(
                "drive_dead_letters",
                dl.delivery_id,
                delivery_id=dl.delivery_id,
                drive_id=dl.drive_id,
                blob=_dump(dead_letter_to_wire(dl)),
            )
        for idem in m.idempotency:
            put(
                "drive_idempotency",
                idem.actor,
                idem.key,
                actor=idem.actor,
                key=idem.key,
                operation_hash=idem.operation_hash,
                result_blob=_dump(idem.result),
                created_at=idem.created_at.isoformat(),
            )
        for prop in m.proposals:
            put(
                "drive_proposals",
                prop.proposal_id,
                proposal_id=prop.proposal_id,
                drive_id=prop.drive_id,
                blob=_dump(pack_transition_proposal(prop)),
            )
        for outbox_id in m.outbox_dispatched:
            where = "WHERE outbox_id = ?"
            conn.execute(
                f"UPDATE drive_outbox SET dispatched = 1 {where}", (outbox_id,)
            )
            found = conn.execute(f"SELECT seq FROM drive_outbox {where}", (outbox_id,))
            written |= {row_key("drive_outbox", seq) for (seq,) in found.fetchall()}
        for delivery_id in m.deleted_deliveries:
            conn.execute(
                "DELETE FROM drive_deliveries WHERE delivery_id = ?", (delivery_id,)
            )
            written.add(row_key("drive_deliveries", delivery_id))
        for proposal_id in m.deleted_proposals:
            conn.execute(
                "DELETE FROM drive_proposals WHERE proposal_id = ?", (proposal_id,)
            )
            written.add(row_key("drive_proposals", proposal_id))
        for drive_id in m.deleted_drives:
            # The actor-keyed idempotency ledger is global and must survive Drive pruning.
            for table in _DRIVE_PER_DRIVE_TABLES:
                conn.execute(f"DELETE FROM {table} WHERE drive_id = ?", (drive_id,))
        return written

    async def get_drive(self, drive_id: str) -> DriveRecord | None:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT blob FROM drives WHERE drive_id = ?", (drive_id,)
            ).fetchall()
        )
        return unpack_drive_record(_load(rows[0][0])) if rows else None

    async def get_assignment(self, drive_id: str) -> DriveAssignment | None:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT blob FROM drive_assignments WHERE drive_id = ?", (drive_id,)
            ).fetchall()
        )
        return unpack_drive_assignment(_load(rows[0][0])) if rows else None

    async def get_delivery(self, delivery_id: str) -> DriveDelivery | None:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT blob FROM drive_deliveries WHERE delivery_id = ?",
                (delivery_id,),
            ).fetchall()
        )
        return unpack_drive_delivery(_load(rows[0][0])) if rows else None

    async def get_idempotency(self, actor: str, key: str) -> IdempotencyRecord | None:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT operation_hash, result_blob, created_at FROM "
                "drive_idempotency WHERE actor = ? AND key = ?",
                (actor, key),
            ).fetchall()
        )
        if not rows:
            return None
        op_hash, result_blob, created_at = rows[0]
        return IdempotencyRecord(
            actor=actor,
            key=key,
            operation_hash=op_hash,
            result=_load(result_blob),
            created_at=parse_dt(created_at),
        )

    async def get_proposal(self, proposal_id: str) -> DriveTransitionProposal | None:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT blob FROM drive_proposals WHERE proposal_id = ?", (proposal_id,)
            ).fetchall()
        )
        return unpack_transition_proposal(_load(rows[0][0])) if rows else None

    async def all_proposals(self) -> list[DriveTransitionProposal]:
        rows = await self._repo._run(
            lambda c: c.execute("SELECT blob FROM drive_proposals").fetchall()
        )
        return [unpack_transition_proposal(_load(r[0])) for r in rows]

    async def all_idempotency(self) -> list[IdempotencyRecord]:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT actor, key, operation_hash, result_blob, created_at "
                "FROM drive_idempotency"
            ).fetchall()
        )
        return [
            IdempotencyRecord(
                actor=actor,
                key=key,
                operation_hash=op_hash,
                result=_load(result_blob),
                created_at=parse_dt(created_at),
            )
            for actor, key, op_hash, result_blob, created_at in rows
        ]

    async def all_drives(self) -> list[DriveRecord]:
        rows = await self._repo._run(
            lambda c: c.execute("SELECT blob FROM drives").fetchall()
        )
        return [unpack_drive_record(_load(r[0])) for r in rows]

    async def all_deliveries(self) -> list[DriveDelivery]:
        rows = await self._repo._run(
            lambda c: c.execute("SELECT blob FROM drive_deliveries").fetchall()
        )
        return [unpack_drive_delivery(_load(r[0])) for r in rows]

    async def all_dead_letters(self) -> list[DriveDeadLetter]:
        rows = await self._repo._run(
            lambda c: c.execute("SELECT blob FROM drive_dead_letters").fetchall()
        )
        return [dead_letter_from_wire(_load(r[0])) for r in rows]

    async def deliveries_for_drive(self, drive_id: str) -> list[DriveDelivery]:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT blob FROM drive_deliveries WHERE drive_id = ?", (drive_id,)
            ).fetchall()
        )
        return [unpack_drive_delivery(_load(r[0])) for r in rows]

    async def progress_for_drive(self, drive_id: str) -> list[DriveProgress]:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT blob FROM drive_progress WHERE drive_id = ? ORDER BY seq",
                (drive_id,),
            ).fetchall()
        )
        return [unpack_drive_progress(_load(r[0])) for r in rows]

    async def audit_for_drive(self, drive_id: str) -> list[DriveAuditRecord]:
        rows = await self._repo._run(
            lambda c: c.execute(
                "SELECT blob FROM drive_audit WHERE drive_id = ? ORDER BY seq",
                (drive_id,),
            ).fetchall()
        )
        return [unpack_drive_audit(_load(r[0])) for r in rows]

    async def outbox_entries(
        self, *, include_dispatched: bool
    ) -> list[DriveOutboxEntry]:
        sql = "SELECT blob, dispatched FROM drive_outbox"
        if not include_dispatched:
            sql += " WHERE dispatched = 0"
        sql += " ORDER BY seq"
        rows = await self._repo._run(lambda c: c.execute(sql).fetchall())
        return [
            replace(outbox_from_wire(_load(blob)), dispatched=bool(dispatched))
            for blob, dispatched in rows
        ]


class SqliteDriveRepository(BaseDriveRepository):
    """Durable Drive repository over one dedicated ``sqlite3`` connection."""

    def __init__(
        self,
        path: str | Path,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
        busy_timeout_ms: int = 5000,
        read_only: bool = False,
        offline_session_path=None,
        beside_writer: bool = False,
    ) -> None:
        super().__init__(clock=clock, id_factory=id_factory)
        self._path = str(path)
        self._busy_timeout_ms = busy_timeout_ms
        self._read_only = read_only
        self._offline_session_path = offline_session_path
        self._beside_writer = beside_writer
        self._snapshot: OfflineDriveSnapshot | None = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="drive")
        self._conn: sqlite3.Connection | None = None
        self._hold: FileHold | None = None
        self._opened = False
        self._closed = False
        # Read-only access must not create the database or its parent directory.
        if self._path != ":memory:" and not read_only:
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._storage_key: Hashable = (
            id(self) if self._path == ":memory:" else file_key(self._path)
        )

    def _new_transaction(self) -> _SqliteDriveTransaction:
        return _SqliteDriveTransaction(self)

    def _storage(self) -> Hashable:
        return self._storage_key

    @property
    def durability(self) -> str:
        return "persistent"

    async def _run(self, fn: Callable[[sqlite3.Connection], Any]) -> Any:
        if self._closed:
            raise DriveRepositoryClosedError(
                "Drive repository is closed; its executor has been shut down"
            )
        loop = asyncio.get_running_loop()
        try:
            return await loop.run_in_executor(self._executor, self._on_worker, fn)
        except RuntimeError as exc:
            # Closing can race with scheduling, so normalize executor shutdown errors.
            if self._closed or "after shutdown" in str(exc):
                raise DriveRepositoryClosedError(
                    "Drive repository closed while an operation was in flight"
                ) from exc
            raise
        except sqlite3.Error as exc:
            if self._read_only:
                raise _readonly_open_error(self._path, exc) from exc
            why = computer_refusal(exc, self._path)
            away = is_cut_off(exc, self._path)
            raise (DriveStorageAwayError if away else DriveStorageError)(
                str(why or f"Drive store {self._path!r} failed: {exc}")
            ) from exc

    def _on_worker(self, fn: Callable[[sqlite3.Connection], Any]) -> Any:
        try:
            if self._hold is not None and not self._hold.is_current():
                raise sqlite3.OperationalError("disk I/O error")
            return fn(self._conn)
        except sqlite3.Error as exc:
            if not self._read_only and is_cut_off(exc, self._path):
                # The next transaction opens the file that is there then.
                self._opened = False
                with suppress(OSError, sqlite3.Error):
                    self._close_conn()
                let_go_of(self._path)
            raise

    async def _ensure_open(self) -> None:
        if self._opened:
            return
        self._none_at = None
        await self._run(lambda _c: self._open_conn())
        self._opened = self._conn is not None

    def _open_conn(self) -> None:
        if self._conn is not None:
            return
        if self._read_only:
            self._open_conn_readonly()
            return
        folder = Path(self._path).parent
        if not folder.is_dir():
            raise DriveStorageAwayError(str(file_gone(folder)))
        with alone_while_made(self._path):
            self._open_conn_writable()

    def _open_conn_writable(self) -> None:
        hold = FileHold(self._path)
        conn = sqlite3.connect(
            self._path, check_same_thread=False, isolation_level=None
        )
        # Set the connection-only timeout before read-only schema validation.
        # Validation must precede WAL or DDL so unsupported stores remain untouched.
        conn.execute(f"PRAGMA busy_timeout = {self._busy_timeout_ms}")
        self._validate_existing_schema(conn)
        conn.execute(f"PRAGMA journal_mode = {journal_mode(self._path)}")
        conn.executescript(DRIVE_SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO drive_meta(key, value) VALUES('schema_version', ?)",
            (str(DRIVE_SCHEMA_VERSION),),
        )
        self._conn, self._hold = conn, hold
        hold.take()

    def _open_conn_readonly(self) -> None:
        busy = self._busy_timeout_ms
        if self._beside_writer:
            snapshot = open_running_drive_snapshot(self._path, busy_timeout_ms=busy)
        elif self._offline_session_path is None:
            raise DriveConflictError("offline session path is required for saved reads")
        else:
            snapshot = open_offline_drive_snapshot(
                self._offline_session_path, self._path, busy_timeout_ms=busy
            )
        conn = snapshot.connection
        try:
            self._validate_existing_schema(conn)
        except (sqlite3.Error, DriveError) as exc:
            snapshot.close()
            if isinstance(exc, DriveError):
                raise
            raise _readonly_open_error(self._path, exc) from exc
        self._snapshot = snapshot
        self._conn = conn

    def _validate_existing_schema(self, conn: sqlite3.Connection) -> None:
        """Validate an existing schema without mutating the database.

        Fresh or unseeded databases are left for the caller to initialize. Invalid
        or unsupported versions close the connection before raising.
        """
        has_meta = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='drive_meta'"
        ).fetchone()
        if has_meta is None:
            return
        row = conn.execute(
            "SELECT value FROM drive_meta WHERE key = 'schema_version'"
        ).fetchone()
        if row is None:
            return
        try:
            found = _parse_schema_version(row[0])
        except ValueError as exc:
            conn.close()
            raise DriveSchemaVersionError(
                f"Drive store {self._path!r} has an unparseable schema version "
                f"{row[0]!r}; refusing to open (migration required)"
            ) from exc
        if found > DRIVE_SCHEMA_VERSION:
            conn.close()
            raise DriveSchemaVersionError(
                f"Drive store {self._path!r} declares schema version {found}, but "
                f"this build supports at most {DRIVE_SCHEMA_VERSION}; a newer build "
                "wrote it (migration required)"
            )

    def close_blocking(self) -> None:
        """Synchronously and idempotently close the connection and worker thread.

        Dropping the handle before file operations is required on Windows.
        """
        if self._closed:
            return
        self._closed = True
        self._none_at = None
        try:
            self._executor.submit(self._close_conn).result()
        except Exception as exc:  # pragma: no cover
            logger.warning("Drive connection close failed", error=str(exc))
        finally:
            self._executor.shutdown(wait=True)

    def _close_conn(self) -> None:
        """Close on the worker after any queued connection initialization."""
        try:
            if self._hold is not None:
                self._hold.release()
            if self._snapshot is not None:
                self._snapshot.close()
            elif self._conn is not None:
                self._conn.close()
        finally:
            if self._hold is not None:
                self._hold.close()
            self._snapshot = None
            self._conn = None

    async def close(self) -> None:
        self.close_blocking()

    async def list_saved_rows(
        self, query: DriveQuery
    ) -> list[tuple[DriveRecord, DriveAssignment | None]]:
        try:
            async with self._txn() as txn:
                pairs = []
                for record in await txn.all_drives():
                    assignment = await txn.get_assignment(record.drive_id)
                    if matches_query(query, record, assignment):
                        pairs.append((record, assignment))
                pairs.sort(key=lambda ra: (ra[0].created_at, ra[0].drive_id))
                return pairs[: query.limit] if query.limit is not None else pairs
        except DriveError:
            raise
        except (
            json.JSONDecodeError,
            UnicodeError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
        ) as exc:
            raise DriveError(
                f"Drive sidecar {self._path!r} contains an invalid saved row: {exc}"
            ) from exc


def _readonly_open_error(path: str, exc: sqlite3.Error) -> DriveError:
    message = str(exc).lower()
    if isinstance(exc, sqlite3.OperationalError) and any(
        token in message for token in ("locked", "busy", "readonly", "read-only")
    ):
        return DriveConflictError(
            f"Drive sidecar {path!r} is held by a live writer; not readable offline"
        )
    return DriveError(f"Drive sidecar {path!r} could not be read offline: {exc}")


def open_drive_repository_readonly(sidecar_path, *, session_path):
    """Open a saved-session Drive sidecar for offline reads."""
    return SqliteDriveRepository(
        sidecar_path,
        read_only=True,
        busy_timeout_ms=_READONLY_BUSY_TIMEOUT_MS,
        offline_session_path=session_path,
    )


def open_running_drive_repository(sidecar_path) -> SqliteDriveRepository:
    """What a sidecar has now that another process has open; only for reads."""
    return SqliteDriveRepository(
        sidecar_path,
        read_only=True,
        busy_timeout_ms=_READONLY_BUSY_TIMEOUT_MS,
        beside_writer=True,
    )


# What was opened with a new session, until the first who asks takes it.
_opened_ahead: WeakKeyDictionary[Any, SqliteDriveRepository] = WeakKeyDictionary()


def open_with_new_session(session_store: Any) -> None:
    """Open the Drives of a session that has just been made, in the thread that made it;
    :func:`open_session_drive_repository` then has them at once (blocking)."""
    try:
        _opened_ahead[session_store] = open_session_drive_repository(session_store)
    except Exception as error:
        # Whoever asks for them meets it again, and tells of it.
        logger.debug("Drives of a new session not opened", error=str(error))


def open_session_drive_repository(
    session_store: Any, *, read_only: bool = False
) -> SqliteDriveRepository:
    """Open a session's Drive sidecar and register its blocking closer.

    Legacy same-file Drive tables migrate once. Registering the closer ensures the
    sidecar handle is released before the session performs file operations.
    """
    sidecar = drive_sidecar_path(session_store.path)
    if read_only:
        return SqliteDriveRepository(sidecar, read_only=True)
    if (ahead := _opened_ahead.pop(session_store, None)) is not None:
        return ahead
    _migrate_same_file_drives(str(session_store.path), sidecar)
    repo = SqliteDriveRepository(sidecar)
    session_store.register_companion_closer(repo.close_blocking)
    return repo
