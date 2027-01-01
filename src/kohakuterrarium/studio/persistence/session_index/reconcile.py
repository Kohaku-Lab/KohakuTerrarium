"""Reconciler — sync the central session index against the disk.

Full reconciliation rereads every canonical session file; incremental
reconciliation only rereads files whose WAL-aware ``(mtime, size)`` fingerprint
changed. Both modes remove entries for missing files.

Disk snapshots use selective read-only queries. Parallel reads retain the
conservative CPU and descriptor budget used by the original store readers.
"""

import os
import threading
import time
from collections.abc import Callable, Collection, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from functools import cache, partial
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER, workers_of
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.repair.check import is_damaged
from kohakuterrarium.session.repair.damage import (
    damage_of,
    is_empty_file,
    known_damage,
    shows_damage,
)
from kohakuterrarium.session.repair.mark import mark_of, wal_bytes
from kohakuterrarium.session.repair.words import UNREADABLE
from kohakuterrarium.session.search.index_files import (
    has_vectors_beside,
    index_files,
    remove_index,
)
from kohakuterrarium.session.search.tables.previous_keys import DIMENSIONS_KEY
from kohakuterrarium.session.search.tables.stored_vectors import STATE_TABLE
from kohakuterrarium.session.search.tables.stored_vectors import TABLE as VECTORS
from kohakuterrarium.session.search.tables.stored_vectors import has_vectors
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import is_fork_of_2_x
from kohakuterrarium.session.store.lifecycle.version import archive_family
from kohakuterrarium.studio.persistence.session_index.entry import (
    SessionIndexEntry,
    _max_mtime_with_wal,
)
from kohakuterrarium.studio.persistence.session_index.exchange import (
    EMPTY_EXCHANGE,
    latest_exchange,
    messages_of,
    primary_agent,
    saved_runs,
)
from kohakuterrarium.studio.persistence.session_index.first_said import (
    first_said,
    heard_before,
    is_same_session,
)
from kohakuterrarium.studio.persistence.session_index.sidecar import NOT_READ
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.viewer.paths import (
    FoundFile,
    session_file_groups,
)
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.fd_limit import soft_fd_limit

logger = get_logger(__name__)


# Reading a file is mostly work in Python: more readers are no faster and keep the
# server from answering meanwhile. The second one is for a slow disk.
_MAX_WORKERS = 2
# Keep the original per-reader descriptor allowance and headroom for
# sockets, config files, and live sessions; do not increase concurrency here.
_FDS_PER_STORE = 20
_FD_HEADROOM = 128
# An old file changed more recently may still be in use by an older KT.
_AT_REST_SECONDS = 60.0
# A file without anything readable, as long as a KT in another process may be making it.
_MAKING_SECONDS = 5.0
# A file in use whose reading took more of the processor than ``DEAR_SECONDS`` is read
# again after so many times as long.
REST = 20
# So often a file is read when its row is written each time before that ends.
_TRIES = 3
DEAR_SECONDS = 0.25
# Until when files rest; those that are due go with the next pass.
_rests_until: dict[str, float] = {}
# When something that the lists show at once was last written to a file.
_news_at: dict[str, float] = {}


def _worker_budget() -> int:
    """Return the reader count the CPU count and descriptor limit allow."""
    cap = min(_MAX_WORKERS, os.cpu_count() or 4)
    soft = soft_fd_limit()
    if soft is None:
        return cap
    return max(1, min(cap, (soft - _FD_HEADROOM) // _FDS_PER_STORE))


class Scan(NamedTuple):
    """The files of a session folder, and which changes of the index came before."""

    revision: int
    groups: list[list[FoundFile]]


@dataclass
class ReconcileReport:
    """What :func:`reconcile` actually did, surfaced to the API.

    ``aborted`` marks a pass that could not scan the session directory and
    therefore left the index untouched.
    """

    read: int
    deleted: int
    total: int
    elapsed_ms: float
    aborted: bool = False
    # Converted sessions whose old file an older KT wrote to since.
    went_on: list[Path] = field(default_factory=list)
    # Files without an entry, because somebody opens or makes them just now.
    in_the_making: list[Path] = field(default_factory=list)
    # All files that gave no entry, whatever the reason.
    unread: list[Path] = field(default_factory=list)
    # What the pass saw, for another one that wants nothing newer.
    scan: Scan | None = None


def _listing_exchange(get_conversation: Callable[[str], Any], meta: dict) -> dict:
    """The primary conversation's latest exchange; empty when unreadable."""
    agent = primary_agent(meta)
    if not agent:
        return dict(EMPTY_EXCHANGE)
    try:
        return latest_exchange(messages_of(get_conversation(agent)))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Conversation exchange unavailable", error=str(exc))
        return dict(EMPTY_EXCHANGE)


def _replayed_conversations(path: Path, meta: dict) -> dict[str, list | None]:
    """The conversations a listing shows of a session, made from its events.

    Empty when the file cannot be read as a store.
    """
    name = primary_agent(meta)
    if not name:
        return {}
    try:
        store = SessionStore.open_readonly(path)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Copy not replayed", path=str(path), error=str(exc))
        return {}
    try:
        return {name: said_with(store, name)}
    finally:
        store.close(update_status=False)


def _has_vector_index(reader: SessionReadView, path: Path) -> bool:
    """Whether there are vectors, in the file, in that of KT 2.2 or beside it."""
    return (
        has_vectors(partial(reader.get, VECTORS))
        or bool(reader.get(STATE_TABLE, DIMENSIONS_KEY))
        or has_vectors_beside(path)
    )


def read_entry_from_disk(
    path: Path, known: dict[str, Any] | None = None, *, leave_talk: bool = False
) -> SessionIndexEntry | None:
    """Build an index entry from a session file, or return ``None`` on failure.

    ``known`` is its row so far: what that heard of the session is not read again. With
    ``leave_talk`` a conversation that had to be made from the whole record is left as
    that row has it.

    A damaged file has an entry that says so. Other failures are retried by later
    reconciliation. The fingerprint is captured
    before opening so writes committed after the read snapshot invalidate
    the entry on the next pass. The source connection is strictly read-only;
    it cannot update counters, schema, status, or checkpoint the writer's WAL.
    """
    try:
        try:
            st = path.stat()
            pre_mtime = _max_mtime_with_wal(path, fallback=st.st_mtime)
            pre_size = st.st_size
        except OSError as exc:
            logger.warning(
                "pre-open stat failed", path=str(path), error=str(exc), exc_info=True
            )
            return None
        damaged = partial(
            _damaged_entry, path, file_mtime=pre_mtime, file_size=pre_size
        )
        if known_damage(path) or is_empty_file(path):
            return damaged()
        with SessionReadView(path) as reader:
            if leave_talk and known:
                meta = reader.load_meta(discover_agents=False)
                leave_talk = is_same_session(known, meta)
            if leave_talk and known:
                # Those that only the record names are found with what was said.
                names = [*meta["agents"], *known["agents"]]
                meta["agents"] = list(dict.fromkeys(names))
                return SessionIndexEntry.from_meta(
                    path=path,
                    meta=meta,
                    preview="",
                    has_vector_index=_has_vector_index(reader, path),
                    file_mtime=pre_mtime,
                    file_size=pre_size,
                    runs=saved_runs(partial(reader.get, "state"), meta),
                ).with_talk_of(known)
            meta = _whole_meta(reader, known)
            if not meta and is_damaged(path):
                return damaged()
            conversation = cache(partial(reader.get, "conversation"))
            if workers_of(meta) or is_fork_of_2_x(meta.get):
                replayed = _replayed_conversations(path, meta)
                conversation = replayed.get if replayed else conversation
            heard = heard_before(known, meta)
            preview = first_said(meta, conversation, reader.events_from, heard=heard)
            return SessionIndexEntry.from_meta(
                path=path,
                meta=meta,
                preview=preview,
                heard=heard,
                has_vector_index=_has_vector_index(reader, path),
                file_mtime=pre_mtime,
                file_size=pre_size,
                exchange=_listing_exchange(conversation, meta),
                runs=saved_runs(partial(reader.get, "state"), meta),
            )
    except SessionNotReadyError:
        logger.debug("session still opening; retry later", path=str(path))
        return None
    except Exception as exc:  # noqa: BLE001
        if shows_damage(exc):
            return damaged()
        logger.warning(
            "read_entry_from_disk failed",
            path=str(path),
            error=str(exc),
            exc_info=True,
        )
        return None


def _whole_meta(reader: SessionReadView, known: dict[str, Any] | None) -> dict:
    """The metadata with every creature that recorded something.

    KT lists who joins, so only a session without a row is looked through for others.
    """
    if known and known["file_size"] != NOT_READ and not known.get("damage"):
        meta = reader.load_meta(discover_agents=False)
        if is_same_session(known, meta):
            names = [*meta["agents"], *known["agents"]]
            return {**meta, "agents": list(dict.fromkeys(names))}
    return reader.load_meta()


def rest_no_more(path: Path) -> None:
    """Have the next pass read ``path``, however long that took the last time."""
    _news_at[file_key(path)] = time.monotonic()
    _rests_until.pop(file_key(path), None)


def _rests(found: FoundFile) -> bool:
    """Whether a file that somebody writes was read a short while ago, which took long."""
    if not _rests_until:
        return False
    key = file_key(found.place)
    until = _rests_until.get(key, 0.0)
    if until and (not found.in_use or until <= time.monotonic()):
        _rests_until.pop(key, None)
        return False
    return bool(until)


def _damaged_entry(
    path: Path, *, file_mtime: float, file_size: int
) -> SessionIndexEntry | None:
    """The entry of a damaged file; None when somebody uses or makes it just now."""
    try:
        damage = damage_of(path)
    except Exception as exc:  # noqa: BLE001 - the next pass looks again
        logger.warning("Damage not judged", path=str(path), error=str(exc))
        return None
    if damage == UNREADABLE and time.time() - file_mtime < _MAKING_SECONDS:
        return None
    logger.warning("Session file is damaged", path=str(path), damage=damage)
    return SessionIndexEntry.of_damaged(
        path, damage, file_mtime=file_mtime, file_size=file_size
    )


def reconcile(
    index: SessionIndex,
    session_dir: Path,
    *,
    full: bool = False,
    workers: int | None = None,
    running: Collection[str] = (),
    on_read: Callable[[int, int], None] | None = None,
    scan: Scan | None = None,
    leave_talk: bool = False,
) -> ReconcileReport:
    """Synchronize the sidecar with canonical files in ``session_dir``.

    Missing files are always removed. ``full`` controls whether unchanged
    fingerprints may skip reads. The report exposes read, deletion, and timing
    counts to callers. A directory scan failure aborts the pass with the index
    untouched, since an unreadable directory is not an empty one.
    ``running`` has the ``session_key`` of files whose sessions keep their entry up
    to date themselves; those are not opened. ``on_read`` hears how many files of how
    many are read. A pass whose index is being closed ends early, as an aborted one.
    ``scan`` is what another pass saw, to go by instead of looking at the folder.
    The file of a running session that takes long to read is read only now and then.
    With ``leave_talk`` a changed file of a session that has been on another machine is
    not read for what was said in it: its row stays without that (``talk_due``).
    """
    with index._reconcile_lock:
        if index._closed:
            raise RuntimeError("Session index is closed")
        return _reconcile(
            index,
            session_dir,
            full=full,
            workers=workers,
            running=running,
            on_read=on_read,
            scan=scan,
            leave_talk=leave_talk and not full,
        )


def is_current(known: tuple[float, int] | None, found: FoundFile) -> bool:
    """Whether an entry with the fingerprint ``known`` was read from the file as it is now.

    The scan has told size and time of a file nobody has open. Of one in use the
    listing may lag behind, so that one is looked at itself.
    """
    if found.in_use:
        return _is_as_it_was(known, found.path)
    return _agree(known, found.stat.st_mtime, found.stat.st_size)


def is_unchanged(row: dict[str, Any], path: Path) -> bool:
    """Whether the file at ``path`` is as it was when its ``row`` was read from it."""
    try:
        return _is_as_it_was((row["file_mtime"], row["file_size"]), path)
    except OSError:
        return False


def _is_as_it_was(known: tuple[float, int] | None, path: Path) -> bool:
    return _agree(known, _max_mtime_with_wal(path), path.stat().st_size)


def _agree(known: tuple[float, int] | None, changed_at: float, size: int) -> bool:
    return bool(known) and abs(known[0] - changed_at) <= 0.001 and known[1] == size


def _source_changed(index: SessionIndex, group: list[FoundFile]) -> bool:
    """Whether an older file of a converted session is not as it was, and at rest."""
    if len(group) < 2:
        return False
    used = group[0]
    marks = (index.get(used.path.name) or {}).get("converted_from") or {}
    for old in group[1:]:
        if old.path.name not in marks or old.path.parent != used.path.parent:
            continue
        if old.stat is None or time.time() - old.stat.st_mtime < _AT_REST_SECONDS:
            continue
        wal = wal_bytes(old.path) if old.in_use else 0
        if mark_of(old.stat, wal) != marks[old.path.name]:
            return True
    return False


def _damage_met_since(index: SessionIndex, found: FoundFile) -> bool:
    """Whether somebody met damage in a file that its entry does not tell of."""
    damage = known_damage(found.place)
    return bool(damage) and (index.get(found.name) or {}).get("damage") != damage


def _is_in_the_making(path: Path) -> bool:
    """Whether a file that gave no entry may give one in a moment."""
    live = live_store_for(path)
    if live is not None and not live.is_ready:
        return True
    try:
        return time.time() - path.stat().st_mtime < _MAKING_SECONDS
    except OSError:
        return False


def _entries_of(
    paths: list[Path],
    workers: int | None,
    known: Callable[[str], dict | None],
    ending: threading.Event,
    leave_talk: bool,
) -> Iterator[SessionIndexEntry | None]:
    """The entry of each path; the paths not reached are left when this is closed.

    No file is begun once ``ending`` is set, and none has an entry then.
    """

    def read(path: Path, row: dict | None) -> SessionIndexEntry | None:
        if ending.is_set():
            return None
        began, at = time.thread_time(), time.monotonic()
        try:
            if leave_talk and row and row.get("workers"):
                return read_entry_from_disk(path, row, leave_talk=True)
            return read_entry_from_disk(path, row)
        finally:
            took = time.thread_time() - began
            key = file_key(path)
            if took > DEAR_SECONDS and _news_at.pop(key, 0.0) < at:
                _rests_until[key] = time.monotonic() + REST * took

    count = workers if workers is not None else min(_worker_budget(), len(paths))
    rows = (known(path.name) for path in paths)
    if count <= 1:
        yield from map(read, paths, rows)
        return
    with ThreadPoolExecutor(max_workers=count) as pool:
        yield from pool.map(read, paths, rows)


def _take_in_again(index: SessionIndex, path: Path, leave_talk: bool) -> None:
    """Bring the row of ``path``, which somebody wrote while the file was read, up to the
    file: what was written may be from before its last change."""
    for _ in range(_TRIES):
        revision, row = index._scan_revision(), index.stored_row(path.name)
        if row is None or is_unchanged(row, path) or index._ending.is_set():
            return
        [entry] = _entries_of([path], 1, lambda _: row, index._ending, leave_talk)
        if entry is None:
            return
        entry = entry.with_known(index.get(entry.filename))
        if index._upsert_if_unchanged(entry, revision):
            return


def _reconcile(
    index: SessionIndex,
    session_dir: Path,
    *,
    full: bool,
    workers: int | None,
    running: Collection[str],
    on_read: Callable[[int, int], None] | None,
    scan: Scan | None,
    leave_talk: bool,
) -> ReconcileReport:
    started = time.monotonic()
    if not session_dir.exists():
        return ReconcileReport(read=0, deleted=0, total=0, elapsed_ms=0.0)

    try:
        if scan is None:
            scan = Scan(index._scan_revision(), session_file_groups(session_dir))
        revision, groups = scan
    except OSError as exc:
        logger.error(
            "session directory scan failed; index left untouched",
            path=str(session_dir),
            error=str(exc),
            exc_info=True,
        )
        return ReconcileReport(
            read=0,
            deleted=0,
            total=index.count(),
            elapsed_ms=(time.monotonic() - started) * 1000.0,
            aborted=True,
        )
    canonical = [group[0] for group in groups]
    on_disk = {found.name: found for found in canonical}
    in_index = set(index.all_filenames())

    # Remove missing files before fingerprint checks so the sidecar reflects
    # current disk membership throughout reconciliation.
    gone = in_index - on_disk.keys()
    for fname in gone:
        index._delete_if_unchanged(fname, revision)
        for path in (session_dir / fname, session_dir / MIRROR_FOLDER / fname):
            if index_files(path) and not any(archive_family(path)):
                remove_index(path)

    # WAL-aware mtimes invalidate active sessions before checkpointing updates
    # the main file, keeping preview, status, and activity metadata current.
    to_read: list[FoundFile] = []
    unread: list[Path] = []
    folders = {found.folder for found in canonical} if running else set()
    keys = {folder: file_key(folder) for folder in folders}
    for fname, found in on_disk.items():
        if (
            running
            and lasting_path(os.path.join(keys[found.folder], os.path.normcase(fname)))
            in running
        ):
            continue
        if full or fname not in in_index:
            to_read.append(found)
            continue
        try:
            current = found.stat is None or is_current(index.fingerprint(fname), found)
        except OSError as exc:
            logger.warning(
                "stat failed; will retry next reconcile",
                path=found.place,
                error=str(exc),
                exc_info=True,
            )
            unread.append(found.path)
            continue
        if _damage_met_since(index, found) or not (current or _rests(found)):
            to_read.append(found)
        elif not leave_talk and (index.stored_row(fname) or {}).get("talk_due"):
            to_read.append(found)

    # The newest first: those stand at the top of a list that is shown meanwhile.
    to_read.sort(key=lambda one: one.stat.st_mtime if one.stat else 0, reverse=True)
    ended = False
    if on_read is not None:
        on_read(0, len(to_read))
    known = (lambda name: None) if full else index.stored_row
    paths, taken_in = [found.path for found in to_read], 0
    written_meanwhile: list[Path] = []
    with closing(
        _entries_of(paths, workers, known, index._ending, leave_talk)
    ) as entries:
        for done, (path, entry) in enumerate(zip(paths, entries), 1):
            if entry is None:
                unread.append(path)
            else:
                entry = entry.with_known(index.get(entry.filename))
                if not index._upsert_if_unchanged(entry, revision):
                    written_meanwhile.append(path)
                taken_in += 1
            if on_read is not None:
                on_read(done, len(to_read))
            if ended := index._ending.is_set():
                break

    for path in written_meanwhile:
        _take_in_again(index, path, leave_talk)

    # A pass that only met what it cannot read writes nothing: the lists would take
    # that for news and ask at once for the next one.
    is_news = taken_in or gone or index.meta_get("last_reconcile_at") is None
    if is_news and not ended:
        index.meta_put("last_reconcile_at", time.time())
    elapsed = (time.monotonic() - started) * 1000.0
    report = ReconcileReport(
        read=len(to_read),
        deleted=len(gone),
        total=len(on_disk),
        elapsed_ms=elapsed,
        aborted=ended,
        went_on=[group[0].path for group in groups if _source_changed(index, group)],
        in_the_making=list(filter(_is_in_the_making, unread)),
        unread=unread,
        scan=scan,
    )
    if report.read or report.deleted:
        logger.info(
            "session index reconciled",
            read=report.read,
            deleted=report.deleted,
            total=report.total,
            elapsed_ms=round(report.elapsed_ms, 1),
            full=full,
        )
    return report
