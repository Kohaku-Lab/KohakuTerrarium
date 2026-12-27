"""Enforce single-writer session access across processes.

Read-only consumers remain lock-free, and operating-system lock ownership is
released automatically when a process exits.
"""

import os
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.occupancy.open_words import OPEN
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import refused

logger = get_logger(__name__)

# How long somebody who writes for a moment is waited for, and between two looks.
_BRIEF_WAIT = 10.0
_PAUSE = 0.02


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


def acquire_writer_lock(
    path: str, *, brief: bool = False, known: FileLock | None = None
) -> FileLock:
    """Acquire the writer lock for session ``path``.

    Return the held lock for release at store close. If another writer owns it,
    raise :class:`SessionLockedError` with the holder's name and process identifier. A
    holder in this same process is reported as such: the message points at the
    live session rather than at a second instance that does not exist.

    ``brief``: it is given back within a moment, by the thread that takes it. Whoever
    wants the lock meanwhile waits here for that instead of being refused. ``known`` is
    the lock to take, of somebody who takes it often.
    """
    lock = known or FileLock(path + ".lock", brief=brief)
    try:
        _acquire_after_brief(lock)
    except FileLockBusy as exc:
        holder = exc.holder_pid
        if lock.is_held_briefly():
            raise SessionLockedError(
                f"Session is being changed: {path}. Try again in a moment.",
                holder_pid=holder,
            ) from exc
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


def _acquire_after_brief(lock: FileLock) -> None:
    """Take ``lock``; one that is held for a moment is waited for (requires blocking)."""
    end = time.monotonic() + _BRIEF_WAIT
    was_brief = True
    while True:
        try:
            return lock.acquire()
        except FileLockBusy:
            # Who has just taken it has not noted yet how long: it is looked at twice.
            is_brief = lock.is_held_briefly()
            if not (is_brief or was_brief) or time.monotonic() > end:
                raise
            was_brief = is_brief
        time.sleep(_PAUSE)


def is_open_elsewhere(path: str | Path) -> bool:
    """Whether another process has the session at ``path`` open (requires blocking)."""
    lock = FileLock(f"{path}.lock")
    try:
        return lock.is_kept() and lock.read_holder_pid() != os.getpid()
    except OSError:
        refused(lock.path)
        return False


def is_being_written(path: str | Path) -> bool:
    """Whether any store has the session at ``path`` open to write (requires blocking)."""
    lock = FileLock(f"{path}.lock")
    try:
        return lock.is_kept()
    except OSError:
        refused(lock.path)
        return False


def release_writer_lock(lock: "FileLock | None") -> None:
    """Release ``lock`` if present. Tolerates ``None`` (read-only opens).

    One on a drive that went away cannot be given back; it ends with its handle.
    """
    if lock is None:
        return
    try:
        lock.release()
    except OSError as error:
        logger.info("Lock not given back", path=str(lock.path), error=str(error))


def close_file(
    file: Any,
    lock: "FileLock | None",
    companion_closers: Iterable[Callable[[], None]] = (),
) -> bool:
    """Close companions (LIFO), then the file with its tables; release the lock.

    A failure to close the file propagates; the writer lock is released even then.
    Return True only when companions succeeded and every native handle was released.
    """
    released = True
    try:
        for closer in reversed(list(companion_closers)):
            try:
                closer()
            except Exception:
                released = False
                logger.warning("Companion closer failed at close", exc_info=True)
        return dispose(file) and released
    finally:
        release_writer_lock(lock)


def discard_partial_open(file: Any, path: str) -> bool:
    """Release the file after a store construction failure.

    Return True only when nothing of it can be open: ``file`` is ``None`` when it failed
    to open, which proves nothing.
    """
    if file is None:
        return False
    try:
        return dispose(file)
    except Exception:
        logger.warning("partial-open cleanup failed", path=path, exc_info=True)
        return False
