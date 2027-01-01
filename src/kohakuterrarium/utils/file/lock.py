"""Cross-platform exclusive advisory file lock.

POSIX uses ``fcntl.flock``; Windows uses ``msvcrt.locking``. Both are
exclusive and non-blocking — :meth:`FileLock.acquire` raises
:class:`FileLockBusy` immediately when another process (or another open
handle in this process) already holds the lock, rather than waiting.

The OS releases the lock automatically when the holding process exits or
crashes, so a lock left behind by a killed process does not wedge the
next opener — this is the key advantage over a status flag written into
a data file.

Byte-0 is reserved as the locked *anchor*; the holder pid is written
starting at byte 1. This matters on Windows, where ``msvcrt.locking``
takes a **mandatory** byte-range lock: a process holding byte 0 would
make byte 0 unreadable by any other handle. Keeping the pid out of the
locked byte lets :meth:`read_holder_pid` read it (by seeking past byte 0)
from a contending process for diagnostics. POSIX ``flock`` is whole-file
+ advisory, so the same layout works there unchanged.

The platform-specific ``fcntl`` / ``msvcrt`` imports live inside the
acquire/release methods on purpose: only one of the two modules exists
on any given OS, so importing both at module top would fail.
"""

import os
import sys
import time
from contextlib import suppress
from pathlib import Path
from typing import IO

from kohakuterrarium.utils.file.atomic import patiently
from kohakuterrarium.utils.process.name import process_name

# Byte 0 is the locked anchor; the pid line lives at this offset so the
# (Windows-mandatory) lock never overlaps the pid payload.
_PID_OFFSET = 1
# The last line of the record of one who holds it for a moment.
_BRIEF = "brief"
# How often, and how far apart, a lock is tried again that others only look at.
_LOOKS, _LOOK_SECONDS = 100, 0.002


class FileLockBusy(RuntimeError):
    """Raised when the lock is already held by another fd/process."""

    def __init__(self, message: str, holder_pid: int | None = None) -> None:
        super().__init__(message)
        self.holder_pid = holder_pid


class FileLock:
    """An exclusive advisory lock around a sidecar lock file.

    Unlike a ``with`` block, the lock is meant to be held for the
    lifetime of an owning object: call :meth:`acquire` once and
    :meth:`release` on teardown. It is also usable as a context manager.
    With ``keep_open`` the file stays open between uses, for a lock taken
    many times a second; :meth:`close` then ends its use. Without
    ``note_holder`` the content of the file is left alone, for a lock file
    that belongs to another program. A ``brief`` one is noted as held for a
    moment only, so that whoever finds it taken may wait.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        keep_open: bool = False,
        note_holder: bool = True,
        brief: bool = False,
    ) -> None:
        self.path = Path(path)
        self._fh: IO[bytes] | None = None
        self._keep_open = keep_open
        self._note_holder = note_holder
        self._brief = brief
        # The open file of an unheld ``keep_open`` lock.
        self._idle: IO[bytes] | None = None

    @property
    def held(self) -> bool:
        return self._fh is not None

    def read_holder_pid(self) -> int | None:
        """Best-effort: the pid recorded in the lock file, if any.

        Reads from byte ``_PID_OFFSET`` so it never touches the locked
        anchor byte — on Windows the anchor is a mandatory lock and
        reading it from a contending process would raise ``Permission
        denied``.
        """
        try:
            return int(self._read_record()[0])
        except (OSError, ValueError, IndexError):
            return None

    def read_holder_name(self) -> str:
        """Best-effort: what the holder is called, or an empty string."""
        try:
            return self._read_record()[2]
        except (OSError, IndexError):
            return ""

    def is_held_briefly(self) -> bool:
        """Best-effort: whether the holder has said that it holds it for a moment only.

        Who has just taken it says so a moment later, which is waited for.
        """
        for _ in range(_LOOKS):
            try:
                record = self._read_record()
            except OSError:
                return False
            if record:
                return record[3:] == [_BRIEF]
            if not self.is_taken():
                return True
            time.sleep(_LOOK_SECONDS)
        return False

    def is_taken(self) -> bool:
        """Whether anybody holds it, found out without taking it."""
        if self._fh is not None:
            return True
        try:
            with patiently(lambda: open(self.path, "rb", buffering=0)) as fh:
                return self._is_locked(fh)
        except FileNotFoundError:
            return False

    def is_kept(self) -> bool:
        """Whether anybody holds it for longer than a moment."""
        return self.is_taken() and not self.is_held_briefly()

    def _read_record(self) -> list[str]:
        with open(self.path, "rb") as fh:
            fh.seek(_PID_OFFSET)
            return fh.read(512).decode("utf-8", "replace").splitlines()

    def acquire(self) -> None:
        """Acquire the lock. Raise :class:`FileLockBusy` if contended."""
        if self._fh is not None:
            return
        fh, self._idle = self._idle, None
        while True:
            if fh is None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                fh = patiently(lambda: open(self.path, "ab+"))
            self._take(fh)
            if not self._is_deleted(fh):
                break
            # The next one takes the file that is there now.
            fh.close()
            fh = None
        if self._note_holder:
            self._write_holder(fh)
        self._fh = fh

    def _is_deleted(self, fh: IO[bytes]) -> bool:
        """Whether the last holder deleted the file, and it is not the lock any more."""
        found = os.fstat(fh.fileno())
        if os.name == "nt" or found.st_nlink:
            return False
        try:
            return not os.path.samestat(found, self.path.stat())
        except FileNotFoundError:
            return True

    def _take(self, fh: IO[bytes]) -> None:
        """Lock ``fh``; it is put away when somebody else has the lock."""
        try:
            self._acquire(fh)
        except FileLockBusy as exc:
            # Annotate with the recorded holder pid before bubbling up.
            exc.holder_pid = self.read_holder_pid()
            self._put_away(fh)
            raise
        except BaseException:
            fh.close()
            raise

    def _write_holder(self, fh: IO[bytes]) -> None:
        # Record holder pid, acquisition time and name for diagnostics. Byte 0 is
        # a one-byte anchor (the locked byte); the pid line starts at
        # byte ``_PID_OFFSET`` so it stays readable while the lock is held.
        try:
            fh.seek(0)
            fh.truncate()
            holder = f"{os.getpid()}\n{time.time()}\n{process_name()}\n"
            holder += f"{_BRIEF}\n" if self._brief else ""
            # Past the buffer, which a full disk would leave for ``close`` to fail with.
            os.write(fh.fileno(), b"\n" + holder.encode())
        except OSError:
            pass

    def release(self) -> None:
        """Release the lock if held. Idempotent.

        The sidecar lock file is deliberately NOT unlinked. Unlinking
        races: between unlock and unlink another process can acquire the
        same path, and the unlink would then orphan its inode so a third
        opener creates a fresh file and locks a different inode —
        split-brain. The OS advisory lock (released on ``close``) is the
        real token; a leftover ``.lock`` sidecar is harmless.
        """
        if self._fh is None:
            return
        fh, self._fh = self._fh, None
        if self._note_holder and not self._brief:
            # The next holder is not taken for this one before it has said who it is.
            with suppress(OSError):
                fh.truncate(_PID_OFFSET)
        try:
            self._release(fh)
        except BaseException:
            fh.close()
            raise
        self._put_away(fh)

    def remove(self) -> None:
        """Release the lock if held and delete its file, with what it was for.

        Who waits for it takes the lock of a new file then. Windows deletes no file
        that is open: one that somebody took meanwhile stays.
        """
        if os.name != "nt":
            self.path.unlink(missing_ok=True)
        self.release()
        if os.name == "nt":
            with suppress(PermissionError):
                patiently(lambda: self.path.unlink(missing_ok=True))

    def _put_away(self, fh: IO[bytes]) -> None:
        """Keep an unlocked file for the next use, or close it."""
        if self._keep_open:
            self._idle = fh
        else:
            fh.close()

    def close(self) -> None:
        """Release the lock if held and close its file."""
        self._keep_open = False
        self.release()
        if self._idle is not None:
            self._idle.close()
            self._idle = None

    def __enter__(self) -> "FileLock":
        self.acquire()
        return self

    def __exit__(self, *exc) -> None:
        self.release()

    # ── platform primitives ────────────────────────────────────────────

    @staticmethod
    def _acquire(fh: IO[bytes]) -> None:
        if sys.platform == "win32":
            import msvcrt

            # ``msvcrt.locking`` locks ``nbytes`` from the CURRENT file
            # position, so seek to 0 and lock exactly the anchor byte.
            # Seeking first also avoids a stale, non-empty ``.lock`` left
            # by a crash causing a lock at EOF (a non-zero offset).
            try:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as e:
                raise FileLockBusy(str(e)) from e
        else:
            import fcntl

            for _ in range(_LOOKS):
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except OSError as e:
                    busy = e
                # Who only looks (``is_taken``) shares it, for a moment.
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
                except OSError:
                    break
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                time.sleep(_LOOK_SECONDS)
            raise FileLockBusy(str(busy)) from busy

    @staticmethod
    def _is_locked(fh: IO[bytes]) -> bool:
        if sys.platform == "win32":
            # The anchor byte cannot be read while somebody else holds it.
            try:
                fh.read(1)
            except PermissionError:
                return True
            return False
        import fcntl

        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        return False

    @staticmethod
    def _release(fh: IO[bytes]) -> None:
        if sys.platform == "win32":
            import msvcrt

            try:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        else:
            import fcntl

            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass


__all__ = ["FileLock", "FileLockBusy"]
