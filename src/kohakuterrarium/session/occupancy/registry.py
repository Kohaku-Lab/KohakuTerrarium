"""Registry of session files held open by a live ``SessionStore`` in this process.

Readers ask it for the store of a file and have that write out first what waits.
"""

import threading
import weakref
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.utils.file.beside import file_identity

_lock = threading.RLock()
_open: dict[str, list["weakref.ReferenceType[Any]"]] = {}
# Files that another one is put in the place of just now.
_replaced: set[str] = set()
# The stores that write to a file and are about to close it, by file.
_leaving: dict[str, "weakref.ReferenceType[Any]"] = {}


def register_open_store(path: str | Path, store: Any) -> None:
    """Record ``store`` as holding ``path`` open, before it opens it.

    Raises :class:`SessionLockedError` while the file is being replaced.
    """
    key = file_identity(path)
    with _lock:
        if key in _replaced:
            raise SessionLockedError(f"Session file {path} is being repaired")
        _open.setdefault(key, []).append(weakref.ref(store))


@contextmanager
def replacing(
    path: str | Path, wanted: Callable[[], bool] = lambda: True
) -> Iterator[bool]:
    """Have no store of this process open ``path`` in the block.

    False when it has to stay: a store has it open, somebody else replaces it, or it is
    not ``wanted`` any more, which is asked while nobody can begin either.
    """
    key = file_identity(path)
    with _lock:
        mine = key not in _replaced and live_store_for(path) is None and wanted()
        if mine:
            _replaced.add(key)
    try:
        yield mine
    finally:
        if mine:
            with _lock:
                _replaced.discard(key)


def is_replaced(path: str | Path) -> bool:
    """Whether another file is being put in the place of ``path`` in this process."""
    return bool(_replaced) and file_identity(path) in _replaced


def unregister_open_store(path: str | Path, store: Any) -> None:
    """Forget ``store``; other handles on the same path stay registered."""
    key = file_identity(path)
    with _lock:
        remaining = [ref for ref in _open.get(key, []) if ref() not in (None, store)]
        if remaining:
            _open[key] = remaining
        else:
            _open.pop(key, None)


def note_leaving(path: str | Path, store: Any) -> None:
    """Say that ``store``, the writer of ``path``, closes it now or in a moment."""
    with _lock:
        _leaving[file_identity(path)] = weakref.ref(store)


def note_left(store: Any) -> None:
    """The file of ``store`` is closed, and its writer lock given back."""
    with _lock:
        for key in [key for key, ref in _leaving.items() if ref() in (None, store)]:
            del _leaving[key]


def leaving_store_of(path: str | Path) -> Any | None:
    """The writer of ``path`` in this process that is about to close it, or ``None``."""
    with _lock:
        ref = _leaving.get(file_identity(path)) if _leaving else None
        return None if ref is None else ref()


def take_away(
    path: str | Path, files: Iterable[Path], writes: Callable[[Any], bool]
) -> bool:
    """Delete ``files``, which are the session at ``path``, unless a store of this process
    ``writes`` to it. None begins to open it meanwhile."""
    with _lock:
        stores = [ref() for ref in _open.get(file_identity(path), ())]
        if any(store is not None and writes(store) for store in stores):
            return False
        for file in files:
            file.unlink(missing_ok=True)
        return True


def live_store_for(path: str | Path) -> Any | None:
    """Return a store that holds ``path`` open in this process, or ``None``."""
    with _lock:
        stores = (ref() for ref in _open.get(file_identity(path), ())) if _open else ()
        return next((store for store in stores if store is not None), None)
