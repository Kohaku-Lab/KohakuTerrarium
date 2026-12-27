"""Shared scan coordination for consumers of a session-directory index."""

import threading
from collections.abc import Collection
from pathlib import Path
from typing import Any

from kohakuterrarium.session.repair.older import keep_older_writes
from kohakuterrarium.studio.persistence.session_index import (
    open_session_index,
    sidecar_path_for,
)
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    ReconcileReport,
    Scan,
    read_entry_from_disk,
    reconcile,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.utils.file.computer import unreadable_for_room
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import found_at, refused

logger = get_logger(__name__)


class _Folder:
    """The looks at one session folder: one at a time, each with a number."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.waiting = 0
        # The number of the newest scan, and what it saw while others wait.
        self.scans = 0
        self.scan: Scan | None = None
        # The number of the newest scan that the whole index was brought up to.
        self.whole = 0
        # What the last pass could not read.
        self.unread: list[Path] = []

    def tell(self) -> None:
        """Say what the index lacks since the last pass."""
        for path in self.unread:
            refused(path)


# One for each session folder this process has listed: a handful.
_folders: dict[str, _Folder] = {}
_folders_lock = threading.Lock()


def _keep(session: Path) -> bool:
    """Whether what an older KT wrote became a session of its own."""
    try:
        return keep_older_writes(session) is not None
    except Exception as exc:  # noqa: BLE001 - the list comes without it
        logger.warning(
            "Old file of a session not looked at", path=str(session), error=str(exc)
        )
        return False


def list_again(path: Path) -> None:
    """Read the session at ``path`` anew for the list of its folder, if there is one."""
    folder = listing_folder(path)
    if not sidecar_path_for(folder).exists():
        return
    try:
        if entry := read_entry_from_disk(path):
            open_session_index(folder).upsert(entry)
    except Exception as exc:  # noqa: BLE001 - the list only shows it later
        logger.warning("session not listed again", path=str(path), error=str(exc))


def _look(index: SessionIndex, session_dir: Path, **how: Any) -> ReconcileReport:
    """One pass; on a full disk an aborted one, and the index stays as it was."""
    try:
        return reconcile(index, session_dir, **how)
    except Exception as exc:
        if not unreadable_for_room(exc, session_dir):
            raise
        logger.warning(
            "The disk is full: the session list is not brought up to date",
            path=str(session_dir),
        )
        return ReconcileReport(
            read=0, deleted=0, total=index.count(), elapsed_ms=0.0, aborted=True
        )


def reconcile_guarded(
    session_dir,
    index,
    *,
    full_rescan: bool,
    running: Collection[str] = (),
    leave_talk: bool = False,
) -> None:
    """Run one reconcile for a burst of concurrent refresh requests.

    Callers take turns. One that waited goes by a scan that began after it came: it
    has nothing to do when the whole index is up to that scan, else it takes it over.
    So a burst costs at most two scans of the folder, and each caller still gets the
    changes that made it ask. ``full_rescan`` reads everything again.

    While the files are read behind the lists that are shown nobody waits for it. That
    is told with ``found_at``, and what cannot be read now with ``refused``.

    A pass that failed leaves no scan to go by; when the disk is full the lists show what
    the index has. One that left out the files of
    ``running`` sessions (see ``reconcile``) did not bring up the whole index.
    With ``leave_talk`` rows may lack what was said last, see ``late_talk``.
    """
    if index.reads_behind and not full_rescan:
        found_at()
        return
    key = file_key(session_dir)
    with _folders_lock:
        folder = _folders.setdefault(key, _Folder())
        came_at = folder.scans
        folder.waiting += 1
    with folder.lock:
        with _folders_lock:
            folder.waiting -= 1
        if not full_rescan and folder.whole > came_at:
            folder.tell()
            return
        seen = folder.scan if not full_rescan and folder.scans > came_at else None
        folder.scan = None
        if seen is None:
            folder.scans += 1
        how = {"running": running, "leave_talk": leave_talk}
        report = _look(index, session_dir, full=full_rescan, scan=seen, **how)
        if any([_keep(path) for path in report.went_on]):
            # The new sessions are in the list this request gives.
            folder.scans += 1
            report = _look(index, session_dir, **how)
        folder.unread = [session_dir] if report.aborted else report.unread
        folder.tell()
        if report.aborted:
            return
        if not running:
            folder.whole = folder.scans
        folder.scan = report.scan if folder.waiting else None
