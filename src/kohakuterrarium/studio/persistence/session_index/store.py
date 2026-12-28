"""SessionIndex — central per-session_dir sidecar for fast listing + search.

A single ``<session_dir>/.kt-index.kvault`` sidecar contains metadata entries,
full-text search rows, and index metadata. Entry rows are keyed by session
filename; search-row values store the same filename to avoid a separate row-ID
mapping.

The index is long-lived and tolerates concurrent processes through
KohakuVault's WAL and busy retries. Entry updates are last-writer-wins, and each
index leaves a mark after a write, by which the others know to read the rows again.

Where a full disk keeps the sidecar from being opened, the index is in memory, begun
with what the sidecar has, until there is room.
"""

import time
from collections.abc import Collection, Iterable, Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, replace
from functools import cache
from pathlib import Path
from threading import Event, RLock
from typing import Any
from uuid import uuid4

from kohakuterrarium.session.files import (
    lasting_path,
    name_with_version,
    version_in_name,
)
from kohakuterrarium.session.given import is_only_a_pearl
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.vault.handles import dispose, let_go
from kohakuterrarium.session.vault.io import (
    key_text,
    read_prefix,
    scan_keys,
    write_rows,
)
from kohakuterrarium.session.vault.library import KVault, Vault, open_table
from kohakuterrarium.session.vault.pages import PAGE_SIZE, shrink_pages
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.session.search.query import (
    WORDS,
    searched_words,
    typing_expressions,
)
from kohakuterrarium.studio.persistence.session_index.entry import (
    SCHEMA_VERSION,
    TALK_FIELDS,
    SHOWN_FIELDS,
    SessionIndexEntry,
)
from kohakuterrarium.studio.persistence.session_index.folding import (
    PLACES,
    SAID,
    SCORE,
    fold,
    fold_words,
    home_part,
    merged_under,
    nodes_of,
    places_of,
    with_forks,
    with_stop_reasons,
)
from kohakuterrarium.studio.persistence.session_index.older_rows import older_entries
from kohakuterrarium.studio.persistence.session_index.only import EVERYTHING, Only
from kohakuterrarium.studio.persistence.session_index.said.blocks import SaidSince
from kohakuterrarium.studio.persistence.session_index.said.place import (
    place_of,
    places_with,
)
from kohakuterrarium.studio.persistence.session_index.said.table import (
    SaidHit,
    SaidTable,
)
from kohakuterrarium.utils.file.computer import (
    HELD,
    computer_refusal,
    file_gone,
    is_cut_off,
    unreadable_for_room,
)
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.platform.disk_room import is_full
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moved import has_moved, now_at
from kohakuterrarium.utils.timing.found_at import refused

logger = get_logger(__name__)


_ABSENT = object()
# Where the tables of an index are that has no file.
_MEMORY = ":memory:"
# Seconds between two looks whether a full disk has room again.
_LOOK_SECONDS = 5.0
# Sessions and their latest ``last_active`` per ``(node_id, pwd)``.
Counts = dict[tuple[str, str], tuple[int, str]]
# The key of the mark of one open index in ``meta``: how often it wrote.
_WRITER = b"writer:"
_FOLDERS = ("pwd", "config_path")
# In ``meta`` while rows of an index of another version are among the rows.
_OLDER_ROWS = "older_rows"


@dataclass(frozen=True, slots=True)
class IndexReading:
    """How far the first look at the session files of this process has come."""

    done: int
    total: int
    # The files are read because this KT keeps another index than the one before.
    after_update: bool


class SessionIndexPage:
    """Paginated listing result returned by :meth:`SessionIndex.list`."""

    __slots__ = ("rows", "total", "offset", "limit")

    def __init__(
        self,
        rows: list[dict[str, Any]],
        total: int,
        offset: int,
        limit: int,
    ) -> None:
        self.rows = rows
        self.total = total
        self.offset = offset
        self.limit = limit

    def to_dict(self) -> dict[str, Any]:
        return {
            "sessions": self.rows,
            "total": self.total,
            "offset": self.offset,
            "limit": self.limit,
        }


# This order must match ``SessionIndexEntry.to_search_columns``. Changing it
# requires a schema-version bump so the derived sidecar is rebuilt.
SEARCH_COLUMNS = (
    "name",
    "preview",
    "config_path",
    "agents",
    "pwd",
    "terrarium_name",
    "config_type",
    "title",
    "summary",
    "last_user",
    "last_reply",
    "given_by",
)

# Unsupported sort keys fall back to ``last_active``.
_VALID_SORT_KEYS = ("last_active", "created_at", "name", "status", "relevance")


class SessionIndex:
    """Maintain session metadata and full-text search in a derived sidecar.

    The parent directory is created on first use. Schema drift discards the
    sidecar, for all of it can be read again from the session files, which are in
    ``session_dir``, by default beside it; its entries are shown until that is done.
    """

    def __init__(self, sidecar_path: Path, session_dir: Path | None = None) -> None:
        self.session_dir = session_dir or sidecar_path.parent
        # Hook and reconcile workers must not create competing FTS rows for the
        # same filename.
        self._write_lock = RLock()
        self._writer_lock = RLock()
        self._close_lock = RLock()
        self._reconcile_lock = RLock()
        # Held while a file is read behind the lists, see ``late_talk``.
        self._late_lock = RLock()
        self._startup_reconciled = False
        # Set while that first look reads files.
        self.reading: IndexReading | None = None
        # Whether that look runs beside the lists, which show rows of an older index.
        self.reads_behind = False
        self._ending = Event()
        self._revision = 0
        self._entry_revisions: dict[str, int] = {}
        self._clear_revision = 0
        self._writer: ThreadPoolExecutor | None = None
        self._path = str(sidecar_path)
        self._file: Vault | None = None
        sidecar_path.parent.mkdir(parents=True, exist_ok=True)
        # Whether a write failed since the file was last known to be reached.
        self._doubted = False
        self._closed = False
        self._in_memory = False
        self._look_at = 0.0
        self._open(sidecar_path)

    def _open(self, sidecar_path: Path) -> None:
        """Open the sidecar, or an index in memory while its disk is full."""
        # FTS column definitions are fixed at table creation. Purging stale
        # schemas before opening prevents TextVault from reusing an incompatible
        # table that would fail on the next upsert.
        self._hold = FileHold(sidecar_path)
        older: list[SessionIndexEntry] = []
        try:
            self.replaces_older, older = self._purge_if_stale_schema(sidecar_path)
            shrink_pages(sidecar_path)
            self._open_tables(self._path)
            self._take_over(older)
            self._in_memory = False
        except Exception as error:
            let_go(self._file)
            self._hold.close()
            if not unreadable_for_room(error, sidecar_path.parent):
                raise
            logger.warning(
                "The disk is full: the session index is kept in memory",
                path=self._path,
            )
            self._in_memory = True
            self._look_at = time.monotonic() + _LOOK_SECONDS
            self.replaces_older = False
            self._open_tables(_MEMORY)
            if older:
                self._take_over(older)
            else:
                self._begin_with(sidecar_path)
            return
        self._hold.take()

    def _open_tables(self, path: str) -> None:
        self._file = Vault(path, page_size=PAGE_SIZE)
        self._entries = self._rows("entries")
        self._search = self._file.text("search", list(SEARCH_COLUMNS), words=WORDS)
        self._search.enable_auto_pack()
        self._meta = self._rows("meta")
        self._pearls = self._rows("pearls")
        self._pearl_texts = self._rows("pearl_texts")
        self._use = self._rows("token_use")
        self._said = SaidTable(self._file)
        self._mark, self._writes = _WRITER + uuid4().hex.encode(), 0
        # The marks of the other indexes when ``_known`` was read.
        self._others: dict[bytes, int] = {}
        # The rows of ``entries`` by filename, see ``_see_others``.
        self._known: dict[str, dict[str, Any]] | None = None
        # The counts of ``location_counts`` and the revision they are of.
        self._counted: tuple[int, dict[Only, Counts]] | None = None
        # The rows of ``matching`` without a query and the revision they are of.
        self._listed: tuple[int, list[dict[str, Any]]] | None = None
        # What ``shown_stamp`` answered and the revision it is of.
        self._stamped: tuple[int, int] | None = None
        self._stamp_schema()
        self._drop_marks()

    def _rows(self, table: str) -> KVault:
        rows = self._file.kv(table)
        rows.enable_auto_pack()
        return rows

    @contextmanager
    def _as_one(self) -> Iterator[None]:
        """What is written inside is committed together, or nothing of it.

        A write that may fail alone is in a batch of its own within.
        """
        with self._write_lock:
            try:
                with self._file.batch():
                    yield
            except BaseException:
                self._known = None
                self._said.read_again()
                self._revision += 1
                raise

    @contextmanager
    def _if_room(self) -> Iterator[None]:
        """What is written inside can be read again from the sessions, so that a full disk
        goes without it."""
        try:
            yield
        except Exception as error:
            if not unreadable_for_room(error, Path(self._path).parent):
                raise
            logger.info("The disk is full: not kept for the next time", path=self._path)

    def _begin_with(self, sidecar_path: Path) -> None:
        """Take what the sidecar has into the index in memory; the rest is read anew.

        The words that were said come back as they are searched for.
        """
        if not sidecar_path.exists():
            return
        kept: list[Any] = []

        def rows(table: str) -> dict[str, Any]:
            kept.append(open_read_table_or_absent(sidecar_path, table, snapshot=True))
            read = read_prefix(kept[-1], what=f"{table} of the session index")
            return {key_text(key): row for key, row in read}

        try:
            meta = rows("meta")
            if not _is_of_now(meta):
                return
            for entry in rows("entries").values():
                self._upsert(SessionIndexEntry(**{**entry, "_search_rowid": 0}))
            for name, table in (
                ("pearls", self._pearls),
                ("pearl_texts", self._pearl_texts),
                ("token_use", self._use),
                ("meta", self._meta),
            ):
                for key, row in (meta if name == "meta" else rows(name)).items():
                    if not key.startswith(_WRITER.decode()):
                        table.put(key, row)
        except Exception as error:  # noqa: BLE001 - the session files have it all
            logger.warning("Session index not read", path=self._path, error=str(error))
        finally:
            for table in kept:
                table.close()

    def _take_over(self, older: list[SessionIndexEntry]) -> None:
        """Store the entries of the index that was here before."""
        if not older:
            return
        try:
            with self._as_one():
                ids = self._search.insert_many(
                    [(entry.to_search_columns(), entry.filename) for entry in older]
                )
                for entry, rowid in zip(older, ids):
                    entry._search_rowid = int(rowid)
                rows = [(one.filename, asdict(one)) for one in older]
                write_rows(self._entries, rows)
                self._meta.put(_OLDER_ROWS, True)
        except Exception as error:  # noqa: BLE001 - the list waits for the files then
            logger.warning("Older rows not taken over", error=str(error))

    @property
    def has_older_rows(self) -> bool:
        """Whether it lists sessions as an index of another version left them."""
        return bool(self._meta.get(_OLDER_ROWS, False))

    def all_read(self) -> None:
        """Every row is now one of this version."""
        self._meta.delete(_OLDER_ROWS)

    def ready(self) -> None:
        """Be open on the file that is there now; raises while its folder is away.

        After a folder that went away came back, the open tables no longer reach it. An
        index in memory stays there until its disk has room.
        """
        path = Path(self._path)
        with self._write_lock:
            if self._closed or self._waits_for_room(path.parent):
                return
            if not self._in_memory and path.exists() and self._reaches():
                return
            if not path.parent.is_dir():
                self._doubted = True
                raise file_gone(path.parent)
            logger.info("Session index opened again", path=self._path)
            # What changed meanwhile is found by looking at the files again.
            self._startup_reconciled = False
            self._doubted = True
            let_go(self._file)
            with suppress(OSError):
                self._hold.release()
            self._hold.close()
            self._open(path)
            self._doubted = False

    def _waits_for_room(self, folder: Path) -> bool:
        if not self._in_memory or not folder.is_dir():
            return False
        if time.monotonic() < self._look_at:
            return True
        self._look_at = time.monotonic() + _LOOK_SECONDS
        return is_full(folder)

    def _reaches(self) -> bool:
        if self._doubted or not self._hold.is_current():
            return False
        try:
            self._meta.get("schema_version")
            return True
        except Exception as error:  # noqa: BLE001 - whatever it is, a new table tells
            refusal = computer_refusal(error, self._path)
            return refusal is not None and refusal.code == HELD

    def _stamp_schema(self) -> None:
        """Persist schema telemetry and the authoritative FTS column order.

        Drift detection trusts ``search_columns`` because a historical migration
        could update the scalar version without recreating the FTS table.
        """
        if self._meta.get("schema_version") != SCHEMA_VERSION:
            self._meta.put("schema_version", SCHEMA_VERSION)
        if self._meta.get("search_columns") != list(SEARCH_COLUMNS):
            self._meta.put("search_columns", list(SEARCH_COLUMNS))

    @staticmethod
    def _purge_if_stale_schema(
        sidecar_path: Path,
    ) -> tuple[bool, list[SessionIndexEntry]]:
        """Delete sidecars whose stored FTS column order is not current.

        Tells whether the one before was of another version, with its entries.

        A meta-only probe avoids opening the search table. Missing, unreadable,
        reordered, or changed columns, and any schema-version mismatch,
        invalidate the database and its WAL/SHM companions. Raises when only the full
        disk keeps it from being read.
        """
        if not sidecar_path.exists():
            return False, []
        stored: Any = None
        stored_version: Any = None
        meta = None
        try:
            meta = open_table(sidecar_path, "meta")
            if "search_columns" in meta:
                stored = meta.get("search_columns")
            if "schema_version" in meta:
                stored_version = meta.get("schema_version")
        except Exception as exc:  # noqa: BLE001
            if unreadable_for_room(exc, sidecar_path.parent):
                raise
            logger.warning(
                "Session index meta probe failed; rebuilding sidecar",
                path=str(sidecar_path),
                error=str(exc),
            )
            stored = "__unreadable__"
        finally:
            if meta is not None:
                try:
                    dispose(meta)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "meta probe close failed", error=str(exc), exc_info=True
                    )
        if _is_of_now({"schema_version": stored_version, "search_columns": stored}):
            return False, []
        replaces = stored_version not in (None, SCHEMA_VERSION)
        older = older_entries(sidecar_path) if replaces else []
        logger.info(
            "Session index schema drift; purging sidecar",
            stored_version=stored_version,
            current_version=SCHEMA_VERSION,
            stored_columns=stored,
            current_columns=list(SEARCH_COLUMNS),
            path=str(sidecar_path),
        )
        for suffix in ("", "-wal", "-shm"):
            target = Path(str(sidecar_path) + suffix)
            try:
                target.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning(
                    "Failed to remove stale sidecar file",
                    path=str(target),
                    error=str(exc),
                )
        # Rows of a file that somebody holds are still there.
        return replaces, [] if sidecar_path.exists() else older

    def submit_update(self, entry: SessionIndexEntry) -> Future:
        """Queue a captured entry on the index's single shared writer.

        Only ready snapshots enter this queue, so a busy session store cannot
        stall other sessions' updates. Closing drains accepted entries first.
        """
        with self._writer_lock:
            if self._closed:
                raise RuntimeError("SessionIndex is closed")
            if self._writer is None:
                self._writer = ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="kt-index"
                )
            return self._writer.submit(self.upsert, entry)

    def upsert(self, entry: SessionIndexEntry) -> None:
        """Insert or update an entry and its FTS row by filename.

        Existing search row IDs are reused to keep the index compact, and a row
        with the same text is left alone. A missing or externally removed
        search row is recreated transparently. The first entry of a converted
        session takes the place of the one of its older file.
        """
        with self._write_lock:
            self.ready()
            try:
                with self._as_one():
                    self._upsert(entry)
                    self._leave_mark()
            except Exception as error:
                self._doubted = is_cut_off(error, self._path)
                raise

    def _upsert(self, entry: SessionIndexEntry) -> None:
        cols = entry.to_search_columns()
        self._mark_changed(entry.filename)
        existing = self._entries.get(entry.filename)
        rowid = int((existing or {}).get("_search_rowid", 0))
        if rowid:
            try:
                if self._search.get_by_id(rowid)[0] != cols:
                    with self._file.batch():
                        self._search.update(rowid, cols, entry.filename)
                entry._search_rowid = rowid
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "FTS row missing; reinserting",
                    rowid=rowid,
                    error=str(exc),
                    exc_info=True,
                )
                entry._search_rowid = int(
                    self._search.insert(cols, value=entry.filename)
                )
        else:
            entry._search_rowid = int(self._search.insert(cols, value=entry.filename))
        row = asdict(entry)
        self._entries.put(entry.filename, row)
        self._kept()[entry.filename] = row
        if existing is None:
            self._drop_older(entry.filename)

    def _drop_older(self, filename: str) -> None:
        """Remove the rows of the session of ``filename`` in older formats."""
        version = version_in_name(Path(filename))
        older = [name_with_version(filename, one) for one in range(1, version)]
        for other in [lasting_path(filename), *older] if version else []:
            if self.fingerprint(other) is not None:
                self.delete(other)

    def _drop_marks(self) -> None:
        """Forget the marks there are; an index that is open just reads once more."""
        try:
            for key in scan_keys(self._meta, _WRITER):
                self._meta.delete(key)
        except Exception as exc:  # noqa: BLE001 - they only take a little room
            logger.info("marks of the session index stay", error=str(exc))

    def _leave_mark(self) -> None:
        """Tell the indexes of other processes that rows changed."""
        self._writes += 1
        self._meta.put(self._mark, self._writes)

    def _see_others(self) -> None:
        """Have the rows read again when another process wrote since they were."""
        try:
            marks = dict(read_prefix(self._meta, _WRITER, what="index mark"))
        except Exception as exc:  # noqa: BLE001 - what is known stays good to show
            logger.info("marks of the session index not read", error=str(exc))
            refused(self._path)
            return
        marks.pop(self._mark, None)
        if marks != self._others:
            self._others, self._known = marks, None
            self._said.read_again()
            self._revision += 1

    def shown_stamp(self) -> tuple[int, ...]:
        """Another one once a list of these sessions tells something else of one.

        When a session was used last and what its creatures answered does not count.
        """
        with self._write_lock:
            self._see_others()
            if self._stamped is None or self._stamped[0] != self._revision:
                kept = sorted(self._kept().items())
                told = [(n, [row.get(f) for f in SHOWN_FIELDS]) for n, row in kept]
                self._stamped = self._revision, hash(repr(told))
            return (self._stamped[1],)

    @property
    def revision(self) -> int:
        """Another number after any change of a row, by whatever process."""
        return self._scan_revision()

    @property
    def revisions(self) -> tuple[int, ...]:
        """:attr:`revision`, in the shape that a list of several folders has."""
        return (self.revision,)

    def _scan_revision(self) -> int:
        """Return the process-local mutation watermark for a directory scan."""
        with self._write_lock:
            self._see_others()
            return self._revision

    def _mark_changed(self, filename: str) -> None:
        self._revision += 1
        self._entry_revisions[filename] = self._revision

    def _changed_since(self, filename: str, revision: int) -> bool:
        return (
            max(self._clear_revision, self._entry_revisions.get(filename, 0)) > revision
        )

    def _upsert_if_unchanged(self, entry: SessionIndexEntry, revision: int) -> None:
        """Apply a scan result only when no newer local mutation supersedes it."""
        with self._write_lock:
            if not self._changed_since(entry.filename, revision):
                self.upsert(entry)

    def _delete_if_unchanged(self, filename: str, revision: int) -> None:
        """Remove a missing file only when its indexed entry is unchanged."""
        with self._write_lock:
            if not self._changed_since(filename, revision):
                self.delete(filename)

    def upsert_many(self, entries: Iterable[SessionIndexEntry]) -> int:
        n = 0
        for e in entries:
            self.upsert(e)
            n += 1
        return n

    def delete(self, filename: str) -> bool:
        """Remove both the KVault row and its FTS twin.

        Returns ``True`` when something was removed, ``False`` when
        the filename was already absent.
        """
        with self._as_one():
            self._mark_changed(filename)
            self._pearls.delete(filename)
            self._pearl_texts.delete(filename)
            self._use.delete(filename)
            self._said.delete(filename)
            self._kept().pop(filename, None)
            existing = self._entries.get(filename, _ABSENT)
            if existing is _ABSENT:
                return False
            rowid = int((existing or {}).get("_search_rowid", 0))
            if rowid:
                try:
                    with self._file.batch():
                        self._search.delete(rowid)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "FTS row already gone",
                        rowid=rowid,
                        error=str(exc),
                        exc_info=True,
                    )
            self._entries.delete(filename)
            self._leave_mark()
            return True

    def clear(self) -> None:
        """Wipe every table — used on schema bumps and explicit rebuild."""
        with self._as_one():
            self._revision += 1
            self._clear_revision = self._revision
            self._entry_revisions.clear()
            self._known = None
            self._entries.clear()
            self._search.clear()
            self._pearls.clear()
            self._pearl_texts.clear()
            self._use.clear()
            self._said.clear()
            self._leave_mark()

    def get(self, filename: str) -> dict[str, Any] | None:
        entry = self._kept().get(filename)
        return None if entry is None else _strip_internal(entry)

    def stored_row(self, filename: str) -> dict[str, Any] | None:
        """The row as it is stored, internal fields included; not to be changed."""
        return self._kept().get(filename)

    def lacking_talk(self) -> list[Path]:
        """The files whose rows still lack what was said last."""
        with self._write_lock:
            rows = list(self._kept().values())
        return [self.path_of(row["filename"]) for row in rows if row.get("talk_due")]

    @contextmanager
    def reading_late(self) -> Iterator[bool]:
        """A file is read behind the lists in the block; whether the index is open for it."""
        with self._late_lock:
            yield not (self._closed or self._ending.is_set())

    def keep_talk(self, entry: SessionIndexEntry) -> bool:
        """Put what ``entry`` knows of the conversation into its row, which lacks that.

        The rest of the row may be newer. True when the session went on since the file
        was read, and the row still lacks something.
        """
        with self._write_lock:
            row = self.stored_row(entry.filename)
            if row is None or not row.get("talk_due") or entry.damage:
                return False
            goes_on = row["file_mtime"] > entry.file_mtime + 0.001
            talk = {name: getattr(entry, name) for name in TALK_FIELDS}
            talk["agents"] = list(dict.fromkeys([*row["agents"], *entry.agents]))
            known = SessionIndexEntry.from_dict(row)
            self.upsert(replace(known, **talk, talk_due=goes_on))
            return goes_on

    def fingerprint(self, filename: str) -> tuple[float, int] | None:
        d = self._kept().get(filename)
        if d is None:
            return None
        return (float(d.get("file_mtime", 0.0)), int(d.get("file_size", 0)))

    def all_filenames(self) -> list[str]:
        with self._write_lock:
            return list(self._kept())

    def _kept(self) -> dict[str, dict[str, Any]]:
        """The stored rows by filename, read from the table once; not to be changed.

        Who needs what other processes wrote calls :meth:`_see_others` before.
        """
        if (known := self._known) is None:
            with self._write_lock:
                known = self._known = {
                    str(row["filename"]): row
                    for _, row in read_prefix(self._entries, what="index entry")
                    if isinstance(row, dict)
                }
        return known

    def rows(self) -> Iterator[dict[str, Any]]:
        """All entries as they are stored, internal fields included.

        Folders of this computer are where they are after a move of KT.
        """
        with self._write_lock:
            self._see_others()
            kept = with_forks(list(self._kept().values()))
        moved, now = has_moved(), cache(now_at)
        for entry in map(dict, kept):
            if moved and not entry.get("node_id"):
                entry |= {name: now(entry.get(name) or "") for name in _FOLDERS}
            yield entry

    def iter_entries(self) -> Iterator[dict[str, Any]]:
        """Yield all entries without internal search fields.

        Full scans support aggregation; filtered and paginated callers should
        use :meth:`list` to benefit from FTS and sorting.
        """
        for entry in self.rows():
            yield _strip_internal(entry)

    def stored(self) -> list[dict[str, Any]]:
        """All rows as they are stored, to choose from for :meth:`as_one`."""
        return list(self.rows())

    @staticmethod
    def as_one(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """``rows`` of :meth:`stored` as listing rows, those of one team as one."""
        return [_strip_internal(row) for row in fold(rows, rows)]

    def home_of(self, name: str) -> dict[str, Any] | None:
        """The entry whose folder and machine the listed row of session ``name`` has."""
        entry = home_part(name, self.rows())
        return None if entry is None else _strip_internal(entry)

    def names(self) -> set[str]:
        """The names sessions of this folder are opened by."""
        return {str(entry.get("name") or "") for entry in self.rows()}

    def count(self) -> int:
        return len(self._kept())

    @property
    def folders(self) -> tuple[Path, ...]:
        """The session folder it lists, as the one part of a list of folders."""
        return (self.session_dir,)

    def path_of(self, filename: str) -> Path:
        """Where a listed file lies: in the folder, or with those of other machines."""
        folder = self.session_dir
        here, mirrored = folder / filename, folder / MIRROR_FOLDER / filename
        return mirrored if mirrored.is_file() and not here.is_file() else here

    def location_counts(self, only: Only = EVERYTHING) -> Counts:
        """Listed sessions and latest ``last_active`` per ``(node_id, pwd)``.

        One pass over the entry table; project grouping folds these pairs.
        """
        with self._write_lock:
            self._see_others()
            revision = self._revision
            if has_moved():
                # Where a moved folder is can change without a change of the rows.
                key = ("locations", self._path, revision, only)
                counted = once(key, lambda: count_locations(self.matching(only=only)))
                return dict(counted)
            if self._counted is None or self._counted[0] != revision:
                self._counted = revision, {}
            counted = self._counted[1]
            if only not in counted:
                counted[only] = count_locations(self.matching(only=only))
            return dict(counted[only])

    def any_merged(self, names: Collection[str]) -> bool:
        """Whether one of ``names`` was merged into another session."""
        rows = self._kept().values()
        return any(row.get("merged_into") and row.get("name") in names for row in rows)

    def merged_under(self, name: str) -> list[dict[str, Any]]:
        """The sessions that were merged into ``name`` and are listed as that one."""
        return [_strip_internal(row) for row in merged_under(name, self.rows())]

    def matching(
        self,
        *,
        search: str = "",
        status: str | None = None,
        config_type: str | None = None,
        node_id: str | None = None,
        locations: set[tuple[str, str]] | None = None,
        only: Only = EVERYTHING,
        reach: int = 20,
        every_file: bool = False,
    ) -> list[dict[str, Any]]:
        """Every row a query selects, for :func:`page_of`.

        They are not to be changed. A session that was merged into another one is found
        as that one, and a team on several machines as one row, by the words of any of
        them, and the file of a pearl that somebody gave is none, unless ``every_file``,
        which also has the sessions of Studio.
        ``reach`` is the last row the caller shows; a search reads enough hits for it.
        """
        only = replace(only, studio=True) if every_file else only
        q = (search or "").strip()
        if not q:
            rows = self.rows() if every_file else self._all_listed()
        elif every_file:
            every = list(self.rows())
            rows = self._hits(" AND ".join(typing_expressions(q)), every, reach)
        else:
            every = [row for row in self.rows() if not is_only_a_pearl(row)]
            words = typing_expressions(q)
            rows = fold_words([self._hits(w, every, reach) for w in words], every)
        return [
            row
            for row in rows
            if row
            and self._passes(row, status, config_type, node_id, locations)
            and only.takes(row)
        ]

    def _all_listed(self) -> list[dict[str, Any]]:
        """Every row of a list, made once for the rows as they are; not to be changed."""
        with self._write_lock:
            self._see_others()
            # Where a moved folder is can change without a change of the rows.
            if self._listed is None or self._listed[0] != self._revision or has_moved():
                every = [row for row in self.rows() if not is_only_a_pearl(row)]
                self._listed = self._revision, fold(every, every)
            return self._listed[1]

    def _hits(
        self, expression: str, every: list[dict[str, Any]], reach: int
    ) -> list[dict[str, Any]]:
        """The rows of ``every`` a full-text search finds, best first, with a score."""
        if not expression:
            return []
        # Over-fetch before facet filtering. The requested page size prevents
        # full-index programmatic searches from truncating at the HTTP-oriented
        # baseline of 2,000 hits.
        hits = [
            (value, score)
            for _rowid, score, value in self._search.search(
                expression, k=max(2_000, reach * 5, len(every)), escape=False
            )
            if isinstance(value, str) and value
        ]
        # Orphaned FTS rows are absent here; reconciliation owns their cleanup.
        found = {str(row.get("filename") or ""): row for row in every}
        said = self._said.hits(expression)
        # One point more puts what a list shows of a session before what was said in it.
        scores = {name: 1.0 + float(score) for name, score in reversed(hits)}
        inside = {name: score / (1.0 + score) for name, (score, _) in said.items()}
        order = [*(name for name, _ in hits), *sorted(inside, key=inside.get)[::-1]]
        return [
            {
                **found[name],
                SCORE: scores.get(name, inside.get(name, 0.0)),
                SAID: self._said_there(said, name, name not in scores),
            }
            for name in dict.fromkeys(order)
            if name in found
        ]

    def _said_there(self, said: dict, name: str, only: bool) -> tuple[SaidHit, ...]:
        return (SaidHit(self._said, said[name][1], only),) if name in said else ()

    def list(
        self,
        *,
        search: str = "",
        status: str | None = None,
        config_type: str | None = None,
        node_id: str | None = None,
        sort: str = "last_active",
        order: str = "desc",
        limit: int = 20,
        offset: int = 0,
        locations: set[tuple[str, str]] | None = None,
        only: Only = EVERYTHING,
        first: Collection[str] = (),
    ) -> SessionIndexPage:
        """Return a filtered, sorted, optionally searched page.

        Filters use exact equality; ``locations`` keeps only rows whose raw
        ``(node_id, pwd)`` is in the set, and ``only`` narrows further. A row found by
        words said in the session has ``said``, the place of them. The sessions named in
        ``first`` stand before the others, in the same order. Relevance sorting
        preserves the BM25 order and is meaningful only with search text. Limits remain
        unbounded above because programmatic callers request the complete index;
        HTTP callers enforce their own page sizes.
        """
        limit = max(1, int(limit))
        offset = max(0, int(offset))
        rows = self.matching(
            search=search,
            status=status,
            config_type=config_type,
            node_id=node_id,
            locations=locations,
            only=only,
            reach=limit + offset,
        )
        return page_of(
            rows,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
            search=search,
            first=first,
        )

    def _passes(
        self,
        e: dict[str, Any],
        status: str | None,
        config_type: str | None,
        node_id: str | None,
        locations: set[tuple[str, str]] | None = None,
    ) -> bool:
        if status is not None and e.get("status") != status:
            return False
        if config_type is not None and e.get("config_type") != config_type:
            return False
        if node_id is not None and node_id not in nodes_of(e):
            return False
        return locations is None or not locations.isdisjoint(places_of(e))

    def meta_get(self, key: str, default: Any = None) -> Any:
        return self._meta.get(key, default)

    def meta_put(self, key: str, value: Any) -> None:
        self._meta.put(key, value)

    def known_use(self, filename: str) -> dict[str, Any] | None:
        """What :meth:`keep_use` stored for a session file."""
        return self._use.get(filename, None)

    def keep_use(self, filename: str, record: dict[str, Any]) -> None:
        """Store the token use of a session file that is still in the index."""
        with self._if_room(), self._write_lock:
            if filename in self._kept():
                self._use.put(filename, record)

    def known_pearls(self, filename: str) -> dict[str, Any] | None:
        """What :meth:`keep_pearls` stored for a session file."""
        return self._pearls.get(filename, None)

    def keep_pearls(self, filename: str, record: dict[str, Any]) -> None:
        """Store the pearl list of a session file that is still in the index.

        The texts of pearls that are not in it any more go.
        """
        with self._if_room(), self._as_one():
            if self._entries.get(filename) is None:
                return
            self._pearls.put(filename, record)
            if (kept := self._pearl_texts.get(filename, None)) is not None:
                self._put_texts(filename, kept, before=len(kept["texts"]))

    def pearl_texts(self, filename: str) -> dict[str, Any] | None:
        """What :meth:`keep_pearl_texts` stored for a session file."""
        return self._pearl_texts.get(filename, None)

    def keep_pearl_texts(self, filename: str, record: dict[str, Any]) -> None:
        """Store the ``texts`` of the pearls it has, by the name of their file."""
        with self._if_room(), self._write_lock:
            if self._entries.get(filename) is not None:
                self._put_texts(filename, record)

    def _put_texts(
        self, filename: str, record: dict[str, Any], *, before: int = -1
    ) -> None:
        """Write the texts of the pearls the session still has, if not ``before`` many."""
        pearls = (self._pearls.get(filename, None) or {}).get("pearls") or ()
        named = {pearl["artifact"] for pearl in pearls}
        texts = {name: one for name, one in record["texts"].items() if name in named}
        if len(texts) != before:
            self._pearl_texts.put(filename, {**record, "texts": texts})

    def known_said(self, filename: str) -> dict[str, Any] | None:
        """How far the words said in a session file are read, see :class:`SaidTable`."""
        with self._write_lock:
            self._see_others()
            return self._said.state(filename)

    def said_with(self, query: str) -> dict[str, str]:
        """The session files in which each word of ``query`` was said, the last active one
        first, with that part (see :func:`places_with`)."""
        rows = sorted(self.rows(), key=lambda row: str(row.get("last_active") or ""))
        names = [str(row["filename"]) for row in reversed(rows)]
        return places_with(self._said, query, names)

    def keep_said(
        self,
        filename: str,
        stamp: Sequence[Any],
        said: SaidSince,
        before: dict[str, Any] | None,
    ) -> None:
        """Store more words of a session file that is still in the index.

        ``before`` is what :meth:`known_said` answered; when another reader was faster
        nothing is stored.
        """
        with self._if_room(), self._write_lock:
            self._see_others()
            if filename in self._kept() and self._said.state(filename) == before:
                with self._as_one():
                    self._said.add(filename, stamp, said)
                    self._leave_mark()

    def end_reading(self) -> None:
        """Have a look at the session files that runs begin no further file."""
        self._ending.set()

    def close(self) -> None:
        """Release native SQLite handles immediately.

        A look at the session files that still runs ends early.
        """
        self.end_reading()
        with self._close_lock, self._reconcile_lock, self._late_lock:
            with self._writer_lock:
                if self._closed:
                    return
                self._closed = True
                writer, self._writer = self._writer, None
            # Neither submission nor native-write locks may be held while
            # joining: the worker and its completion callbacks need them.
            if writer is not None:
                writer.shutdown(wait=True)
            with self._write_lock:
                self._close_tables()

    def _close_tables(self) -> None:
        """Dispose native handles after the shared writer has drained."""
        self._hold.release()
        try:
            dispose(self._file)
        except Exception as exc:  # noqa: BLE001
            logger.warning("close index failed", error=str(exc), exc_info=True)
        self._hold.close()

    @property
    def path(self) -> str:
        return self._path


def _is_of_now(meta: dict[str, Any]) -> bool:
    """Whether an index with these rows of ``meta`` is laid out as this KT does it."""
    return (
        meta.get("schema_version") == SCHEMA_VERSION
        and isinstance(meta.get("search_columns"), list)
        and meta["search_columns"] == list(SEARCH_COLUMNS)
    )


def count_locations(rows: Iterable[dict[str, Any]]) -> Counts:
    """Number of rows and latest ``last_active`` per place.

    A row counts once in every ``(node_id, pwd)`` it stands for.
    """
    out: Counts = {}
    for row in rows:
        for key in dict.fromkeys(places_of(row)):
            count, latest = out.get(key, (0, ""))
            out[key] = (count + 1, max(latest, str(row.get("last_active") or "")))
    return out


def page_of(
    rows: list[dict[str, Any]],
    *,
    sort: str,
    order: str,
    limit: int,
    offset: int,
    search: str = "",
    first: Collection[str] = (),
) -> SessionIndexPage:
    """Sort stored rows and cut out one page of public rows.

    KohakuVault gives better hits a higher score; ``relevance`` puts those first
    and ``asc`` turns that order round. The rows of the names ``first`` go before all.
    """
    sort = sort if sort in _VALID_SORT_KEYS else "last_active"
    if sort == "relevance":
        rows = sorted(rows, key=lambda e: -e.get(SCORE, 0.0))
        if order == "asc":
            rows.reverse()
    else:
        rows = sorted(rows, key=lambda e: e.get(sort) or "", reverse=order != "asc")
    if first:
        rows = sorted(rows, key=lambda e: e.get("name") not in first)
    words = searched_words(search)
    page = [
        {**_strip_internal(e), "said": place_of(e, e.get(SAID) or (), words)}
        for e in rows[offset : offset + limit]
    ]
    return SessionIndexPage(page, len(rows), offset, limit)


def _strip_internal(e: dict[str, Any]) -> dict[str, Any]:
    """A stored row as a public listing row, with ``stop_reason`` judged now."""
    e = dict(e)
    e.pop("_search_rowid", None)
    e.pop(SCORE, None)
    e.pop(SAID, None)
    e.pop(PLACES, None)
    e.pop("team", None)
    e.pop("kin", None)
    e.pop("heard", None)
    e.pop("talk_due", None)
    return with_stop_reasons(e)
