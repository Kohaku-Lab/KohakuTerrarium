"""Tells who waits on a Drive storage that something was written to it.

Several repository objects of this process may have the same file open, so the
listeners belong to the storage and not to one object.
"""

import threading
from collections.abc import Callable, Hashable

Listener = Callable[[], None]

_lock = threading.Lock()
_listeners: dict[Hashable, list[Listener]] = {}


def watch(storage: Hashable, listener: Listener) -> Callable[[], None]:
    """Call ``listener`` after each write to ``storage``, in the writer's task.

    Returns the function that ends it.
    """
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


def tell(storage: Hashable) -> None:
    """Call every listener of ``storage``."""
    with _lock:
        listeners = list(_listeners.get(storage, ()))
    for listener in listeners:
        listener()


__all__ = ["tell", "watch"]
