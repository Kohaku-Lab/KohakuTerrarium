"""What plugins keep in the ``state`` table."""

import json
from collections.abc import Callable, Collection, Iterable
from typing import Any

from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys

PLUGIN_STATE_PREFIX = "plugin-state:"
# Before the plugin's name, in the key of a row that the whole session shares.
_SHARED_PREFIX = "plugin:"
# A plugin's own key that starts with this stays with the session when it is forked.
NOT_IN_FORKS = "not-in-forks:"


class PluginStateMixin:
    """Tell who follows the store which rows plugins wrote."""

    # Table opened by the handle part.
    state: Any

    def _init_plugin_state(self) -> None:
        self._plugin_state_subscribers: list[Callable[[str], None]] = []

    def tell_plugin_state(self, key: str) -> None:
        """Tell that the row ``key`` of a plugin was written."""
        for told in tuple(self._plugin_state_subscribers):
            told(key)

    def subscribe_plugin_state(self, callback: Callable[[str], None]) -> None:
        """Have ``callback`` told the key of each row a plugin writes from now on."""
        self._plugin_state_subscribers.append(callback)

    def unsubscribe_plugin_state(self, callback: Callable[[str], None]) -> None:
        """Remove a callback; one that is not registered is no error."""
        if callback in self._plugin_state_subscribers:
            self._plugin_state_subscribers.remove(callback)


def keep_plugin_state(store: Any, key: str, value: Any) -> None:
    """Write the row ``key`` of a plugin, and tell who follows the store."""
    store.state[key] = value
    tell = getattr(store, "tell_plugin_state", None)
    if tell is not None:
        tell(key)


def is_plugin_row(key: Any) -> bool:
    """Whether a key of the ``state`` table is one that a plugin's row has."""
    if not isinstance(key, str):
        return False
    if key.startswith(PLUGIN_STATE_PREFIX):
        return True
    _, plugin, own = (*key.split(":", 2), "", "")[:3]
    return key.startswith(_SHARED_PREFIX) and bool(plugin and own)


def plugin_rows(store: Any, *, named: Collection[str] | None = None) -> dict[str, Any]:
    """The ``named`` rows of plugins, or all of them, as far as they can be read."""
    if named is None:
        found = [
            key_text(key)
            for prefix in (PLUGIN_STATE_PREFIX, _SHARED_PREFIX)
            for key in scan_keys(store.state, prefix)
        ]
    else:
        found = list(named)
    keys = [key for key in found if is_plugin_row(key)]
    return dict(read_values(store.state, keys, what="plugin state"))


def plugin_state_prefix(agent_name: str) -> str:
    """Return the persisted key prefix for one creature's plugin state."""
    return f"{PLUGIN_STATE_PREFIX}[{json.dumps(agent_name)},"


def stays_when_forked(key: str) -> bool:
    """Whether a fork of the session begins without the row ``key``."""
    if not key.startswith(PLUGIN_STATE_PREFIX):
        return False
    try:
        *_, own = json.loads(key.removeprefix(PLUGIN_STATE_PREFIX))
    except (TypeError, ValueError):
        return False
    return str(own).startswith(NOT_IN_FORKS)


def plugin_state_agents(keys: Iterable[str]) -> set[str]:
    """The creatures that own the plugin-state rows among ``keys``."""
    found = set()
    for key in keys:
        if key.startswith(PLUGIN_STATE_PREFIX):
            try:
                name, *_ = json.loads(key.removeprefix(PLUGIN_STATE_PREFIX))
            except (TypeError, ValueError):
                continue
            found.add(name)
    return found
