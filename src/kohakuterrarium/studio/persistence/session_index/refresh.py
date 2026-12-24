"""Shared scan coordination for consumers of a session-directory index."""

import threading
from collections.abc import Collection
from pathlib import Path

from kohakuterrarium.session.repair.older import keep_older_writes
from kohakuterrarium.studio.persistence.session_index.reconcile import reconcile
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Per-session-directory reconcile state: a lock serialising scans, plus a
# count of scans started (freshness marker — see ``reconcile_guarded``).
# Entries are never evicted, but the key set is the set of distinct session
# directories this process has listed — a handful in every real deployment.
_RECONCILE_LOCKS: dict[str, threading.Lock] = {}
_RECONCILE_STARTED: dict[str, int] = {}
# Guards creation of the per-directory entries (get-or-create itself is
# racy without it).
_RECONCILE_STATE_LOCK = threading.Lock()


def _reconcile_lock_for(key: str) -> threading.Lock:
    """Return the get-or-create per-directory serialising lock."""
    with _RECONCILE_STATE_LOCK:
        lock = _RECONCILE_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _RECONCILE_LOCKS[key] = lock
        return lock


def _keep(session: Path) -> bool:
    """Whether what an older KT wrote became a session of its own."""
    try:
        return keep_older_writes(session) is not None
    except Exception as exc:  # noqa: BLE001 - the list comes without it
        logger.warning(
            "Old file of a session not looked at", path=str(session), error=str(exc)
        )
        return False


def reconcile_guarded(
    session_dir, index, *, full_rescan: bool, running: Collection[str] = ()
) -> None:
    """Run one reconcile for a burst of concurrent refresh requests.

    Every reconcile opens read snapshots of changed session files, so a
    burst of forced refreshes each running its own directory scan would
    multiply filesystem work and slow the API for everyone.
    Concurrent callers serialise on the per-directory lock, and a caller
    skips its own pass only once a scan **started after its arrival** has
    run — that scan's snapshot is at least as fresh as the request, so a
    burst of K refreshes costs at most two scans while ``refresh=true``
    still always reflects the changes that made the client ask. A refresh
    that arrives while no scan is running always scans. ``full_rescan``
    keeps its explicit reread-everything intent and never skips.

    A scan that produced no index update — ``reconcile`` reporting
    ``aborted`` (directory-walk failure) or raising — does not count as
    that fresher scan: the start is rolled back so queued waiters run
    their own pass instead of skipping on a start that reflected no work.
    Nor does one that left out the files of ``running`` sessions (see
    ``reconcile``), since others may need those.
    """
    key = file_key(session_dir)
    lock = _reconcile_lock_for(key)
    # Scans started before our arrival cannot reflect the change that
    # made us ask for a refresh; scans started after it can.
    started_at_arrival = _RECONCILE_STARTED.get(key, 0)
    with lock:
        if not full_rescan and _RECONCILE_STARTED.get(key, 0) > started_at_arrival:
            return
        # Mark the start before scanning so waiters compare against this
        # scan, not against a count that lags the work being done.
        counts = 0 if running else 1
        _RECONCILE_STARTED[key] = _RECONCILE_STARTED.get(key, 0) + counts
        try:
            report = reconcile(index, session_dir, full=full_rescan, running=running)
            if any([_keep(path) for path in report.went_on]):
                # The new sessions are in the list this request gives.
                report = reconcile(index, session_dir, running=running)
        except BaseException:
            _RECONCILE_STARTED[key] -= counts
            raise
        if getattr(report, "aborted", False):
            _RECONCILE_STARTED[key] -= counts
