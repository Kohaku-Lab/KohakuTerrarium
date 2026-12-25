"""Enforce single-writer session access across processes.

Read-only consumers remain lock-free, and operating-system lock ownership is
released automatically when a process exits.
"""

import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.occupancy.open_words import OPEN
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# SessionStore table attributes in close order.
TABLE_ATTRS: tuple[str, ...] = (
    "events",
    "event_paths",
    "meta",
    "state",
    "channels",
    "subagents",
    "jobs",
    "conversation",
    "messages",
    "turn_rollup",
)


def unique_lock_authorities(targets: list[Path], suffix: str) -> list[str]:
    """Return listed targets deduplicated by their physical lock-file identities."""
    identities = {
        os.path.normcase(str(path.parent.resolve() / path.name)) for path in targets
    }
    by_lock = {}
    for path in sorted(identities):
        key = os.path.normcase(str(Path(path + suffix).resolve()))
        by_lock.setdefault(key, path)
    return [by_lock[key] for key in sorted(by_lock)]


def acquire_writer_lock(path: str) -> FileLock:
    """Acquire the writer lock for session ``path``.

    Return the held lock for release at store close. If another writer owns it,
    raise :class:`SessionLockedError` with the holder's name and process identifier. A
    holder in this same process is reported as such: the message points at the
    live session rather than at a second instance that does not exist.
    """
    lock = FileLock(path + ".lock")
    try:
        lock.acquire()
    except FileLockBusy as exc:
        holder = exc.holder_pid
        if holder is not None and holder == os.getpid():
            raise SessionLockedError(
                f"Session is open in this process (pid {holder}): {path}. "
                f"Stop it first.",
                holder_pid=holder,
            ) from exc
        name = lock.read_holder_name() or "another process"
        raise SessionLockedError(
            OPEN.format(name=name, pid=holder, path=path),
            holder_pid=holder,
        ) from exc
    return lock


def is_open_elsewhere(path: str | Path) -> bool:
    """Whether another process has the session at ``path`` open (requires blocking)."""
    lock = FileLock(f"{path}.lock")
    try:
        return lock.is_taken() and lock.read_holder_pid() != os.getpid()
    except OSError:
        return False


def release_writer_lock(lock: "FileLock | None") -> None:
    """Release ``lock`` if present. Tolerates ``None`` (read-only opens)."""
    if lock is not None:
        lock.release()


def close_tables(
    tables,
    lock: "FileLock | None",
    companion_closers: Iterable[Callable[[], None]] = (),
) -> bool:
    """Close companions (LIFO), then every table; release the lock.

    A table close failure propagates after the remaining tables were attempted.
    The writer lock is released even if cleanup fails. Return True only when
    companions succeeded and every native handle was released.
    """
    released = True
    primary: BaseException | None = None
    try:
        for closer in reversed(list(companion_closers)):
            try:
                closer()
            except Exception:
                released = False
                logger.warning("Companion closer failed at close", exc_info=True)
        for table in tables:
            try:
                if not dispose(table):
                    released = False
            except BaseException as exc:
                released = False
                if primary is None:
                    primary = exc
        if primary is not None:
            raise primary
    except BaseException:
        released = False
        raise
    finally:
        release_writer_lock(lock)
    return released


def discard_partial_open(handles: Iterable[tuple[str, Any]], path: str) -> bool:
    """Release handles opened before a store construction failure.

    ``handles`` pairs every expected attribute name with its handle, or ``None``
    when the failure happened before it opened. Every step is best-effort so one
    failing handle cannot keep the others alive. Return True only after every
    expected handle was assigned and released.
    """
    released = True
    for name, table in handles:
        if table is None:
            released = False
            continue
        try:
            if not dispose(table):
                released = False
        except Exception:
            released = False
            logger.warning(
                "partial-open cleanup step failed",
                table=name,
                path=path,
                exc_info=True,
            )
    return released
