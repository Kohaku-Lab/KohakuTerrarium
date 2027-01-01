"""Plain reads of files that a database library of this process may have open.

On Linux and macOS, closing any handle on a file drops the locks of the whole process
on it. So a handle beside an open database is kept until nothing here has it open.
"""

import os
import threading
from collections import deque
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from kohakuterrarium.utils.file.path import coerce_fs_path

_CLOSING_DROPS_LOCKS = os.name != "nt"
_PIECE_BYTES = 1024 * 1024

_lock = threading.Lock()
# How many users in this process have a database open, by its file.
_users: dict[str, int] = {}
# Handles beside an open database, to be closed after its last user.
_kept: dict[str, list[int]] = {}
# Users that went away without a word, each with its handles.
_forgotten: deque[tuple[str, tuple[int, ...]]] = deque()


def file_identity(path: str | Path) -> str:
    """One name for a file, however it is written."""
    return os.path.normcase(str(coerce_fs_path(path).resolve()))


def begin_use(identity: str) -> None:
    """Count one more user of a database; call it before the file is opened."""
    with _lock:
        _settle()
        _users[identity] = _users.get(identity, 0) + 1


def end_use(identity: str, handles: Iterable[int] = ()) -> None:
    """Count one user less, once it has closed the file; its ``handles`` go too."""
    with _lock:
        _settle()
        _end(identity, handles)


@contextmanager
def using(path: str | Path) -> Iterator[None]:
    """Count a user of the database ``path`` that opens and closes it in the block."""
    identity = file_identity(path)
    begin_use(identity)
    try:
        yield
    finally:
        end_use(identity)


def forget_use(identity: str, handles: Iterable[int]) -> None:
    """:func:`end_use` for a user that is being deleted, whatever its thread does now."""
    _forgotten.append((identity, tuple(handles)))


def open_beside(path: str | Path) -> int:
    """A handle to read a database file; :func:`close_beside` ends it."""
    return os.open(coerce_fs_path(path), os.O_RDONLY | getattr(os, "O_BINARY", 0))


def make_file(path: str | Path) -> bool:
    """Take the name ``path`` for a database that is moved there next; False when there is
    a file, or none can be made. Only one of several at once gets the name."""
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        handle = os.open(coerce_fs_path(path), flags, 0o644)
    except OSError:
        return False
    close_beside(path, handle)
    return True


def close_beside(path: str | Path, handle: int) -> None:
    """Close ``handle`` on ``path``, or keep it while the database is in use."""
    identity = file_identity(path)
    with _lock:
        _settle()
        _close(identity, handle)


def _settle() -> None:
    while _forgotten:
        _end(*_forgotten.popleft())


def _end(identity: str, handles: Iterable[int]) -> None:
    for handle in handles:
        _close(identity, handle)
    left = _users.get(identity, 0) - 1
    if left > 0:
        _users[identity] = left
        return
    _users.pop(identity, None)
    for handle in _kept.pop(identity, ()):
        _close(identity, handle)


def _close(identity: str, handle: int) -> None:
    if _CLOSING_DROPS_LOCKS and identity in _users:
        _kept.setdefault(identity, []).append(handle)
        return
    with suppress(OSError):
        os.close(handle)


def read_start(path: str | Path, size: int) -> bytes:
    """The first ``size`` bytes of a database file, fewer when it is shorter."""
    identity = file_identity(path)
    with _lock:
        handle = _kept_handle(identity) if identity in _kept else None
        if handle is not None:
            return os.pread(handle, size, 0)
    handle = open_beside(path)
    try:
        return os.read(handle, size)
    finally:
        close_beside(path, handle)


def read_beside(path: str | Path) -> Iterator[bytes]:
    """All bytes of a database file, piece by piece."""
    handle = open_beside(path)
    try:
        while piece := os.read(handle, _PIECE_BYTES):
            yield piece
    finally:
        close_beside(path, handle)


def _kept_handle(identity: str) -> int | None:
    """A kept handle on the file that lies there now, so that no second one is needed."""
    now = os.stat(identity)
    for handle in _kept[identity]:
        if os.path.samestat(os.fstat(handle), now):
            return handle
    return None
