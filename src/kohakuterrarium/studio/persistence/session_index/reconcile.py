"""Reconciler — sync the central session index against the disk.

Full reconciliation rereads every canonical session file; incremental
reconciliation only rereads files whose WAL-aware ``(mtime, size)`` fingerprint
changed. Both modes remove entries for missing files.

Disk snapshots use selective read-only queries. Parallel reads retain the
conservative CPU and descriptor budget used by the original store readers.
"""

import os
import time
from collections.abc import Callable, Collection
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache, partial
from pathlib import Path
from typing import Any

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.run_state import RUN_PREFIX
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
    prompt_text,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.viewer.paths import (
    FoundFile,
    canonical_files,
)
from kohakuterrarium.utils.fd_limit import soft_fd_limit
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


_MAX_WORKERS = 8
# Keep the original per-reader descriptor allowance and headroom for
# sockets, config files, and live sessions; do not increase concurrency here.
_FDS_PER_STORE = 20
_FD_HEADROOM = 128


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

    Failures are retried by later reconciliation. The fingerprint is captured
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
        with SessionReadView(path) as reader:
            meta = reader.load_meta()
            agent = (meta.get("agents") or [""])[0]
            conversation = cache(partial(reader.get, "conversation"))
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
                run=reader.get("state", f"{RUN_PREFIX}{primary_agent(meta)}"),
            )
    except SessionNotReadyError:
        logger.debug("session still opening; retry later", path=str(path))
        return None
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "read_entry_from_disk failed",
            path=str(path),
            error=str(exc),
            exc_info=True,
        )
        return None


def reconcile(
    index: SessionIndex,
    session_dir: Path,
    *,
    full: bool = False,
    workers: int | None = None,
    running: Collection[str] = (),
) -> ReconcileReport:
    """Synchronize the sidecar with canonical files in ``session_dir``.

    Missing files are always removed. ``full`` controls whether unchanged
    fingerprints may skip reads. The report exposes read, deletion, and timing
    counts to callers. A directory scan failure aborts the pass with the index
    untouched, since an unreadable directory is not an empty one.
    ``running`` has the ``file_key`` of files whose sessions keep their entry up
    to date themselves; those are not opened.
    """
    with index._reconcile_lock:
        if index._closed:
            raise RuntimeError("Session index is closed")
        return _reconcile(
            index, session_dir, full=full, workers=workers, running=running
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


def _reconcile(
    index: SessionIndex,
    session_dir: Path,
    *,
    full: bool,
    workers: int | None,
    running: Collection[str],
) -> ReconcileReport:
    started = time.monotonic()
    revision = index._scan_revision()
    if not session_dir.exists():
        return ReconcileReport(read=0, deleted=0, total=0, elapsed_ms=0.0)

    try:
        canonical = canonical_files(session_dir)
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
            and os.path.join(keys[path.parent], os.path.normcase(fname)) in running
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
        if not current:
            to_read.append(path)

    # Read order is irrelevant because the sidecar is unordered and listings
    # apply their own sort.
    if to_read:
        worker_count = (
            workers if workers is not None else min(_worker_budget(), len(to_read))
        )
        worker_count = max(1, worker_count)
        if worker_count == 1:
            for path in to_read:
                entry = read_entry_from_disk(path)
                if entry is not None:
                    index._upsert_if_unchanged(entry, revision)
        else:
            with ThreadPoolExecutor(max_workers=worker_count) as pool:
                for entry in pool.map(read_entry_from_disk, to_read):
                    if entry is not None:
                        index._upsert_if_unchanged(entry, revision)

    if to_read or gone or index.meta_get("last_reconcile_at") is None:
        index.meta_put("last_reconcile_at", time.time())
    elapsed = (time.monotonic() - started) * 1000.0
    report = ReconcileReport(
        read=len(to_read),
        deleted=len(gone),
        total=len(on_disk),
        elapsed_ms=elapsed,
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
