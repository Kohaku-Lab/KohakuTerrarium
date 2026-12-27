"""Tells who waits on a Drive storage that something was written to it.

Several repository objects of this process may have the same file open, so the
listeners belong to the storage and not to one object.
"""

import threading
from collections.abc import Callable, Collection, Hashable

# The keys of the rows written, None when they are not known one by one.
Written = Collection[str] | None

_lock = threading.Lock()
_listeners: dict[Hashable, list[Callable[[Written], None]]] = {}
_told = 0


def count() -> int:
    """Another number after each write to any storage of this process."""
    return _told


def watch(storage: Hashable, listener: Callable[[], None]) -> Callable[[], None]:
    """Call ``listener`` after each write to ``storage``, in the writer's task.

    Returns the function that ends it.
    """
    return watch_rows(storage, lambda _written: listener())


def watch_rows(
    storage: Hashable, listener: Callable[[Written], None]
) -> Callable[[], None]:
    """As :func:`watch`, with the rows that were written."""
    with _lock:
        _listeners.setdefault(storage, []).append(listener)

    def stop() -> None:
        with _lock:
            left = _listeners.get(storage, [])
            if listener in left:
                left.remove(listener)
            if not left:
                _listeners.pop(storage, None)

    return stop


def tell(storage: Hashable, written: Written = None) -> None:
    """Call every listener of ``storage``."""
    global _told
    with _lock:
        _told += 1
        listeners = list(_listeners.get(storage, ()))
    for listener in listeners:
        listener(written)


__all__ = ["Written", "count", "tell", "watch", "watch_rows"]
