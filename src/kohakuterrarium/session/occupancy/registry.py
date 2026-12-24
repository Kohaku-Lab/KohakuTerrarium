"""Registry of session files held open by a live ``SessionStore`` in this process.

Readers ask it for the store of a file and have that write out first what waits.
"""

import threading
import weakref
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.beside import file_identity

_lock = threading.Lock()
_open: dict[str, list["weakref.ReferenceType[Any]"]] = {}


def register_open_store(path: str | Path, store: Any) -> None:
    """Record ``store`` as holding ``path`` open."""
    with _lock:
        _open.setdefault(file_identity(path), []).append(weakref.ref(store))


def unregister_open_store(path: str | Path, store: Any) -> None:
    """Forget ``store``; other handles on the same path stay registered."""
    key = file_identity(path)
    with _lock:
        remaining = [ref for ref in _open.get(key, []) if ref() not in (None, store)]
        if remaining:
            _open[key] = remaining
        else:
            _open.pop(key, None)


def live_store_for(path: str | Path) -> Any | None:
    """Return a store that holds ``path`` open in this process, or ``None``."""
    with _lock:
        stores = (ref() for ref in _open.get(file_identity(path), ())) if _open else ()
        return next((store for store in stores if store is not None), None)
