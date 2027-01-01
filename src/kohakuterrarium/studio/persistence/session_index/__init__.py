"""Session index sidecar — central listing + FTS5 search.

The KohakuVault sidecar stores session listing entries, full-text search rows,
and reconciliation metadata in one SQLite file. It avoids reopening every
session database for cold listings.

The process cache lock protects construction and disposal only. Per-request
reads and writes rely on SQLite WAL and KohakuVault busy retries. The
reconciliation function remains available from the ``reconcile`` submodule
rather than this package namespace so the submodule attribute is not shadowed.
"""

import os
import threading
from pathlib import Path

from kohakuterrarium.studio.persistence.session_index.entry import (
    SCHEMA_VERSION,
    SessionIndexEntry,
)
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.studio.persistence.session_index.hooks import (
    SessionIndexHook,
    push_index_update,
)
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    ReconcileReport,
    read_entry_from_disk,
    reconcile as _run_reconcile,
)

from kohakuterrarium.studio.persistence.session_index.removed import mark_removed

# Re-exporting a function named ``reconcile`` would shadow the submodule on the
# package object. Callers import that function from its submodule directly.
from kohakuterrarium.studio.persistence.session_index.sidecar import has_index
from kohakuterrarium.studio.persistence.session_index.stats import aggregate_stats
from kohakuterrarium.studio.persistence.session_index.store import (
    SEARCH_COLUMNS,
    IndexReading,
    SessionIndex,
    SessionIndexPage,
)
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.file.share import on_this_computer
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import refused

logger = get_logger(__name__)

__all__ = [
    "SCHEMA_VERSION",
    "SEARCH_COLUMNS",
    "IndexReading",
    "SessionIndex",
    "SessionIndexEntry",
    "SessionIndexHook",
    "SessionIndexPage",
    "ReconcileReport",
    "aggregate_stats",
    "close_session_index",
    "get_session_index_default",
    "has_session_index",
    "index_reading",
    "open_session_index",
    "push_index_update",
    "read_entry_from_disk",
    "ready_indexes",
    "sidecar_path_for",
]


# Keeping the derived sidecar beside sessions makes directory moves
# self-contained; for sessions on a share it is on this computer.
_SIDECAR_NAME = ".kt-index.kvault"

# Completed bootstraps use incremental reconciliation on later starts.
_BOOTSTRAP_FLAG = "bootstrap_completed"

# The pause after each file that is read while lists are shown.
_BETWEEN_SECONDS = 0.002
# When the first look tries files again that somebody opens or makes just then.
_AGAIN_SECONDS = (0.05, 0.2, 0.5)


def sidecar_path_for(session_dir: Path) -> Path:
    """Return the canonical sidecar path for a session directory."""
    return on_this_computer(session_dir) / _SIDECAR_NAME


def has_session_index(session_dir: Path) -> bool:
    """Whether the sessions of a directory were listed before."""
    return has_index(sidecar_path_for(session_dir))


_singletons: dict[str, SessionIndex] = {}
_singleton_lock = threading.Lock()


def _default_session_dir() -> Path:
    """Resolve the default session directory without importing store helpers.

    ``KT_SESSION_DIR`` takes precedence over the configured application
    directory. Keeping this resolver local avoids a circular dependency;
    callers may pass an explicit directory when other override seams apply.
    """
    env = os.environ.get("KT_SESSION_DIR")
    if env:
        return coerce_fs_path(env)
    return config_dir() / "sessions"


def get_session_index_default(session_dir: Path | None = None) -> SessionIndex:
    """Return the lazily opened process-wide index for ``session_dir``.

    A new sidecar receives a full reconciliation. Later process starts perform
    an incremental fingerprint reconciliation so sessions changed by sibling
    processes while the server was down are discovered. Push hooks and explicit
    refreshes handle drift during the current process lifetime. Each normalized
    session directory owns an independent cached index. Callers that come while
    the first one reads the files wait for it; :func:`index_reading` tells how far
    it is. With the rows of an older index nobody waits: they are listed while the
    files are read.
    """
    instance = open_session_index(session_dir)
    if instance._startup_reconciled or instance.reads_behind:
        return instance
    with instance._reconcile_lock:
        if instance._closed:
            raise RuntimeError("Session index is closed")
        if instance._startup_reconciled or instance.reads_behind:
            return instance
        if instance.has_older_rows:
            instance.reads_behind = True
            threading.Thread(
                target=_read_behind, args=(instance,), name="kt-index-read", daemon=True
            ).start()
        else:
            full = instance.meta_get(_BOOTSTRAP_FLAG) != "1"
            _first_look(instance, full=full)
        return instance


def _first_look(instance: SessionIndex, *, full: bool, behind: bool = False) -> None:
    """Bring ``instance`` up to the files, for the first time in this process."""

    def on_read(done: int, total: int) -> None:
        instance.reading = IndexReading(done, total, instance.replaces_older)
        if behind:
            # Who shows the lists meanwhile has the processor in between.
            instance._ending.wait(_BETWEEN_SECONDS)

    try:
        one_reader = {"workers": 1} if behind else {}
        report = _run_reconcile(
            instance, instance.session_dir, full=full, on_read=on_read, **one_reader
        )
        for pause in _AGAIN_SECONDS:
            if report.aborted or not report.in_the_making:
                break
            instance._ending.wait(pause)
            report = _run_reconcile(instance, instance.session_dir)
        if not report.aborted:
            mark_removed(instance)
            instance.meta_put(_BOOTSTRAP_FLAG, "1")
            instance.all_read()
            instance._startup_reconciled = True
    except Exception:
        logger.exception("session index startup reconcile failed; serving stale data")
        refused(instance.path)
    finally:
        instance.reading = None


def _read_behind(instance: SessionIndex) -> None:
    """Read every file of which there is only a row of an older index."""
    try:
        with instance._reconcile_lock:
            if instance._closed:
                return
            _first_look(instance, full=False, behind=True)
            if instance._startup_reconciled:
                # What came or went meanwhile.
                _run_reconcile(instance, instance.session_dir)
    except Exception:
        logger.exception("session index not brought up to date")
    finally:
        instance.reads_behind = False


def index_reading(session_dir: Path) -> IndexReading | None:
    """How far the first look at the files of ``session_dir`` is, while it runs."""
    instance = _singletons.get(file_key(coerce_fs_path(session_dir)))
    return None if instance is None else instance.reading


def open_session_index(session_dir: Path | None = None) -> SessionIndex:
    """The shared index as it is, for a caller that only writes rows of its own.

    It may lack sessions while the first look at the files runs.
    """
    if session_dir is None:
        session_dir = _default_session_dir()
    folder = coerce_fs_path(session_dir)
    cache_key = file_key(folder)
    with _singleton_lock:
        cached = _singletons.get(cache_key)
        if cached is not None:
            cached.ready()
            return cached
        folder = folder.expanduser().resolve(strict=False)
        instance = SessionIndex(sidecar_path_for(folder), folder)
        _singletons[cache_key] = instance
        return instance


def ready_indexes() -> list[SessionIndex]:
    """The open indexes whose first look at the session files is over."""
    with _singleton_lock:
        return [one for one in _singletons.values() if one._startup_reconciled]


def close_session_index() -> None:
    """Idempotently release every cached index's SQLite handles."""
    with _singleton_lock:
        cached = list(_singletons.items())
        # Closing one waits for the file it reads; the others begin none meanwhile.
        for _key, instance in cached:
            instance.end_reading()
        _singletons.clear()
        for cache_key, instance in cached:
            try:
                instance.close()
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "close_session_index failed",
                    path=cache_key,
                    error=str(exc),
                    exc_info=True,
                )
