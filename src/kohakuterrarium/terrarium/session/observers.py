"""Observe session stores as they join an engine.

``engine._session_stores`` is replaced by :class:`ObservingSessionStores`,
which calls each listener ``(graph_id, store)`` whenever a graph gets a store
it did not hold before or a different store than it held (graph merges and
splits re-key stores this way). ``opening`` listeners are called ``(graph_id, path)``
before a new session file is made for a graph, ``saved`` listeners like the first
after each graph checkpoint and :func:`announce_change`, ``gone`` listeners when a graph gives up its
store, ``emptied`` ones when the last creature of a graph was removed, before
the store closes. Higher tiers (the Lab worker, Studio's
live-session list) subscribe without the engine knowing about them.
"""

from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

StoreListener = Callable[[str, Any], None]


class ObservingSessionStores(dict):
    """A ``graph_id → store`` dict that notifies listeners of new stores."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._listeners: list[StoreListener] = []
        self._opening_listeners: list[StoreListener] = []
        self._save_listeners: list[StoreListener] = []
        self._gone_listeners: list[StoreListener] = []
        self._emptied_listeners: list[StoreListener] = []

    def __setitem__(self, key, value) -> None:
        changed = self.get(key) is not value
        super().__setitem__(key, value)
        if changed:
            self._call(self._listeners, key, value)

    def pop(self, key, *default):
        held = key in self
        store = super().pop(key, *default)
        if held:
            self._call(self._gone_listeners, key, store)
        return store

    def announce_opening(self, key: str, path: Path) -> None:
        """Tell the ``opening`` listeners that the graph gets the new file ``path``."""
        self._call(self._opening_listeners, key, path)

    def announce_save(self, key: str) -> None:
        """Tell the ``saved`` listeners that the graph was checkpointed."""
        if key in self:
            self._call(self._save_listeners, key, self[key])

    def announce_emptied(self, key: str) -> None:
        """Tell the ``emptied`` listeners that no creature of the graph is left."""
        if key in self:
            self._call(self._emptied_listeners, key, self[key])

    @staticmethod
    def _call(listeners: list[StoreListener], key: str, value: Any) -> None:
        for listener in list(listeners):
            try:
                listener(key, value)
            except Exception:  # noqa: BLE001 - one listener must not break registration
                logger.exception("session-store listener failed for %r", key)


def observe_session_stores(
    engine: Any,
    listener: StoreListener,
    *,
    opening: StoreListener | None = None,
    saved: StoreListener | None = None,
    gone: StoreListener | None = None,
    emptied: StoreListener | None = None,
) -> ObservingSessionStores:
    """Subscribe the listeners to ``engine``'s stores; idempotent per listener."""
    existing = getattr(engine, "_session_stores", None)
    if isinstance(existing, ObservingSessionStores):
        observing = existing
    else:
        observing = ObservingSessionStores(existing or {})
        engine._session_stores = observing
    if listener not in observing._listeners:
        observing._listeners.append(listener)
    if opening is not None and opening not in observing._opening_listeners:
        observing._opening_listeners.append(opening)
    if saved is not None and saved not in observing._save_listeners:
        observing._save_listeners.append(saved)
    if gone is not None and gone not in observing._gone_listeners:
        observing._gone_listeners.append(gone)
    if emptied is not None and emptied not in observing._emptied_listeners:
        observing._emptied_listeners.append(emptied)
    return observing


def announce_change(engine: Any, graph_id: str) -> None:
    """Tell the ``saved`` listeners that the metadata of a graph's session changed."""
    stores = getattr(engine, "_session_stores", None)
    if isinstance(stores, ObservingSessionStores):
        stores.announce_save(graph_id)
