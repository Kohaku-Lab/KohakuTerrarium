"""What an agent may do while its saved session is not attached yet."""

from typing import Any

from kohakuterrarium.session.store.records.plugin_state import keep_plugin_state


class RestoreHold:
    """Plugin state of an agent that starts before its saved store attaches.

    Reads fall through to the saved store; writes stay here until
    :meth:`commit` stores them.
    """

    def __init__(self, store: Any):
        self._store = store
        self._writes: dict[str, Any] = {}

    def __getitem__(self, key: str) -> Any:
        return self._writes[key] if key in self._writes else self._store.state[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self._writes[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """The held or saved value of ``key``, else ``default``."""
        try:
            return self[key]
        except KeyError:
            return default

    def commit(self) -> None:
        """Write the held values to the saved store."""
        for key, value in self._writes.items():
            keep_plugin_state(self._store, key, value)
        self._writes.clear()
