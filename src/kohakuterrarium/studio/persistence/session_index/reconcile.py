"""Reconciler — sync the central session index against the disk.

Full reconciliation rereads every canonical session file; incremental
reconciliation only rereads files whose WAL-aware ``(mtime, size)`` fingerprint
changed. Both modes remove entries for missing files.

Disk snapshots use selective read-only queries. Parallel reads retain the
conservative CPU and descriptor budget used by the original store readers.
"""

import os
import time
from collections.abc import Callable, Collection, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from functools import cache, partial
from pathlib import Path
from typing import Any

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.machines import workers_of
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
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.studio.persistence.session_index.entry import (
    SessionIndexEntry,
    _max_mtime_with_wal,
)
from kohakuterrarium.studio.persistence.session_index.exchange import (
    EMPTY_EXCHANGE,
    flatten_text,
    is_user_prompt,
    latest_exchange,
    messages_of,
    primary_agent,
    primary_run,
    prompt_text,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.viewer.paths import (
    FoundFile,
    session_file_groups,
)
from kohakuterrarium.utils.fd_limit import soft_fd_limit
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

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


def _worker_budget() -> int:
    """Return the reader count the CPU count and descriptor limit allow."""
    cap = min(_MAX_WORKERS, os.cpu_count() or 4)
    soft = soft_fd_limit()
    if soft is None:
        return cap
    return max(1, min(cap, (soft - _FD_HEADROOM) // _FDS_PER_STORE))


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


_extract_text_preview = flatten_text


def _snapshot_user_preview(snapshot) -> str | None:
    """Latest user prompt; None means a legacy or unreadable snapshot.

    An empty valid snapshot must not resurrect deleted inputs from events.
    """
    messages = messages_of(snapshot)
    if messages is None:
        return None
    for message in reversed(messages):
        if is_user_prompt(message):
            preview = prompt_text(message.get("content"))
            if preview:
                return preview
    return ""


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


def _listing_preview(
    store: SessionStore, meta: dict, get_conversation: Callable[[str], Any]
) -> str:
    agent = (meta.get("agents") or [""])[0]
    if agent:
        try:
            preview = _snapshot_user_preview(get_conversation(agent))
            if preview is not None:
                return preview
        except Exception as exc:  # noqa: BLE001
            logger.warning("Conversation preview unavailable", error=str(exc))
    return _first_user_input_preview(store, meta)


def _first_user_input_preview(store: SessionStore, meta: dict | None = None) -> str:
    """Read only through the primary agent's first nonempty user input.

    Resume normalization repairs tool events but never changes user inputs.
    Reading the ordered physical records avoids replaying every tool payload
    just to produce a listing preview. Re-reading the prefix also observes
    edits and forks without introducing a second, invalidatable cache.
    """
    try:
        if meta is None:
            meta = store.load_meta()
        agent = (meta.get("agents") or [""])[0]
        if not agent:
            return ""
        store.events.flush_cache()
        rows = read_prefix(store.events, f"{agent}:e", what="preview event")
        for _, evt in rows:
            if isinstance(evt, dict) and evt.get("type") == "user_input":
                preview = _extract_text_preview(evt.get("content"))
                if preview:
                    return preview
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "preview read failed; using empty", error=str(exc), exc_info=True
        )
    return ""


def _replayed_conversations(path: Path, meta: dict) -> dict[str, list | None]:
    """The conversations a listing shows of a session that ran on another machine.

    Empty when the file cannot be read as a store.
    """
    names = {*(meta.get("agents") or [""])[:1], primary_agent(meta)} - {""}
    try:
        store = SessionStore.open_readonly(path)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Copy not replayed", path=str(path), error=str(exc))
        return {}
    try:
        return {name: said_with(store, name) for name in names}
    finally:
        store.close(update_status=False)


def _has_vector_index(store: SessionStore) -> bool:
    """Probe vector-index existence from the dimensions state row.

    Avoiding ``HistoryIndex`` prevents three extra native SQLite handles per
    session during reconciliation.
    """
    try:
        if "vec_dimensions" in store.state:
            v = store.state.get("vec_dimensions")
            return isinstance(v, int) and v > 0
    except Exception as exc:  # noqa: BLE001
        logger.warning("vector-index probe failed", error=str(exc), exc_info=True)
    return False


def read_entry_from_disk(path: Path) -> SessionIndexEntry | None:
    """Build an index entry from a session file, or return ``None`` on failure.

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
            meta = reader.load_meta()
            if not meta and is_damaged(path):
                return damaged()
            agent = (meta.get("agents") or [""])[0]
            conversation = cache(partial(reader.get, "conversation"))
            if workers_of(meta):
                replayed = _replayed_conversations(path, meta)
                conversation = replayed.get if replayed else conversation
            preview = _snapshot_user_preview(conversation(agent)) if agent else ""
            if agent and preview is None:
                preview = ""
                for _, event in reader.items("events", prefix=f"{agent}:e"):
                    if isinstance(event, dict) and event.get("type") == "user_input":
                        preview = _extract_text_preview(event.get("content"))
                        if preview:
                            break
            dimensions = reader.get("state", "vec_dimensions")
            return SessionIndexEntry.from_meta(
                path=path,
                meta=meta,
                preview=preview,
                has_vector_index=isinstance(dimensions, int) and dimensions > 0,
                file_mtime=pre_mtime,
                file_size=pre_size,
                exchange=_listing_exchange(conversation, meta),
                run=primary_run(partial(reader.get, "state"), meta),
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


def _damaged_entry(
    path: Path, *, file_mtime: float, file_size: int
) -> SessionIndexEntry | None:
    """The entry of a damaged file; None when it is in use by somebody just now."""
    try:
        damage = damage_of(path)
    except Exception as exc:  # noqa: BLE001 - the next pass looks again
        logger.warning("Damage not judged", path=str(path), error=str(exc))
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
) -> ReconcileReport:
    """Synchronize the sidecar with canonical files in ``session_dir``.

    Missing files are always removed. ``full`` controls whether unchanged
    fingerprints may skip reads. The report exposes read, deletion, and timing
    counts to callers. A directory scan failure aborts the pass with the index
    untouched, since an unreadable directory is not an empty one.
    ``running`` has the ``session_key`` of files whose sessions keep their entry up
    to date themselves; those are not opened. ``on_read`` hears how many files of how
    many are read. A pass whose index is being closed ends early, as an aborted one.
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
        )


def _entry_is_current(index: SessionIndex, found: FoundFile) -> bool:
    """Whether the entry was read from the file as it is now.

    The scan has told size and time of a file nobody has open. Of one in use the
    listing may lag behind, so that one is looked at itself.
    """
    size, changed_at = found.stat.st_size, found.stat.st_mtime
    if found.in_use:
        size = found.path.stat().st_size
        changed_at = _max_mtime_with_wal(found.path)
    cached = index.fingerprint(found.path.name)
    return bool(cached) and abs(cached[0] - changed_at) <= 0.001 and cached[1] == size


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


def _damage_met_since(index: SessionIndex, path: Path) -> bool:
    """Whether somebody met damage in a file that its entry does not tell of."""
    found = known_damage(path)
    return bool(found) and (index.get(path.name) or {}).get("damage") != found


def _entries_of(
    paths: list[Path], workers: int | None
) -> Iterator[SessionIndexEntry | None]:
    """The entry of each path; the paths not reached are left when this is closed."""
    count = workers if workers is not None else min(_worker_budget(), len(paths))
    if count <= 1:
        yield from map(read_entry_from_disk, paths)
        return
    with ThreadPoolExecutor(max_workers=count) as pool:
        yield from pool.map(read_entry_from_disk, paths)


def _reconcile(
    index: SessionIndex,
    session_dir: Path,
    *,
    full: bool,
    workers: int | None,
    running: Collection[str],
    on_read: Callable[[int, int], None] | None,
) -> ReconcileReport:
    started = time.monotonic()
    revision = index._scan_revision()
    if not session_dir.exists():
        return ReconcileReport(read=0, deleted=0, total=0, elapsed_ms=0.0)

    try:
        groups = session_file_groups(session_dir)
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
    on_disk = {found.path.name: found for found in canonical}
    in_index = set(index.all_filenames())

    # Remove missing files before fingerprint checks so the sidecar reflects
    # current disk membership throughout reconciliation.
    gone = in_index - on_disk.keys()
    for fname in gone:
        index._delete_if_unchanged(fname, revision)

    # WAL-aware mtimes invalidate active sessions before checkpointing updates
    # the main file, keeping preview, status, and activity metadata current.
    to_read: list[Path] = []
    folders = {found.path.parent for found in canonical} if running else set()
    keys = {folder: file_key(folder) for folder in folders}
    for fname, found in on_disk.items():
        path = found.path
        if (
            running
            and lasting_path(os.path.join(keys[path.parent], os.path.normcase(fname)))
            in running
        ):
            continue
        if full or fname not in in_index:
            to_read.append(path)
            continue
        try:
            current = found.stat is None or _entry_is_current(index, found)
        except OSError as exc:
            logger.warning(
                "stat failed; will retry next reconcile",
                path=str(path),
                error=str(exc),
                exc_info=True,
            )
            continue
        if not current or _damage_met_since(index, path):
            to_read.append(path)

    # Read order is irrelevant because the sidecar is unordered and listings
    # apply their own sort.
    ended = False
    if on_read is not None:
        on_read(0, len(to_read))
    with closing(_entries_of(to_read, workers)) as entries:
        for done, entry in enumerate(entries, 1):
            if entry is not None:
                entry = entry.with_known(index.get(entry.filename))
                index._upsert_if_unchanged(entry, revision)
            if on_read is not None:
                on_read(done, len(to_read))
            if ended := index._ending.is_set():
                break

    if not ended and (to_read or gone or index.meta_get("last_reconcile_at") is None):
        index.meta_put("last_reconcile_at", time.time())
    elapsed = (time.monotonic() - started) * 1000.0
    report = ReconcileReport(
        read=len(to_read),
        deleted=len(gone),
        total=len(on_disk),
        elapsed_ms=elapsed,
        aborted=ended,
        went_on=[group[0].path for group in groups if _source_changed(index, group)],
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
