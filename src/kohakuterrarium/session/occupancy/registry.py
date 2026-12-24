"""Registry of session files held open by a live ``SessionStore`` in this process.

Two SQLite library copies (Python's ``sqlite3`` and KohakuVault's) must not open
one file in the same process. Readers ask this registry first and read through
the live store when it holds the file. One that needs a handle of its own ends it
with :func:`close_beside`.
"""

import os
import threading
import weakref
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_lock = threading.Lock()
_open: dict[str, list["weakref.ReferenceType[Any]"]] = {}
# What closes the other handles on a file, by its key, once no store has it open.
_parked: dict[str, list[Callable[[], None]]] = {}
# Where closing any handle on a file drops every lock the process has on it.
_CLOSING_DROPS_LOCKS = os.name != "nt"


def _key(path: str | Path) -> str:
    return os.path.normcase(str(coerce_fs_path(path).resolve()))


def register_open_store(path: str | Path, store: Any) -> None:
    """Record ``store`` as holding ``path`` open."""
    with _lock:
        _open.setdefault(_key(path), []).append(weakref.ref(store))


def unregister_open_store(path: str | Path, store: Any) -> None:
    """Forget ``store``; other handles on the same path stay registered."""
    key = _key(path)
    with _lock:
        remaining = [ref for ref in _open.get(key, []) if ref() not in (None, store)]
        if remaining:
            _open[key] = remaining
        else:
            _open.pop(key, None)


def live_store_for(path: str | Path) -> Any | None:
    """Return a store that holds ``path`` open in this process, or ``None``."""
    with _lock:
        return _live(_key(path)) if _open else None


def _live(key: str) -> Any | None:
    return next(iter(_stores(key)), None)


def _stores(key: str) -> list[Any]:
    stores = (ref() for ref in _open.get(key, []))
    return [store for store in stores if store is not None]


def close_beside(path: str | Path, close: Callable[[], None]) -> None:
    """End another handle on ``path`` without taking the lock of a live store.

    ``close`` runs at once, or where that would drop the lock, on the thread that
    closes the last store of this process on the file.
    """
    key = _key(path)
    with _lock:
        if _CLOSING_DROPS_LOCKS and not all(
            getattr(store, "keeps_its_lock", False) for store in _stores(key)
        ):
            _parked.setdefault(key, []).append(close)
            return
    close()


def close_parked(path: str | Path) -> None:
    """Run what :func:`close_beside` left for the end of the last store on ``path``."""
    key = _key(path)
    with _lock:
        waiting = [] if _live(key) is not None else _parked.pop(key, [])
    for close in waiting:
        try:
            close()
        except Exception as exc:
            logger.warning(
                "Handle beside a session not closed", path=str(path), error=str(exc)
            )
