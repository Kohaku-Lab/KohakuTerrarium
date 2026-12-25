"""What plugins keep in the ``state`` table."""

import json
from collections.abc import Iterable
from typing import Any

PLUGIN_STATE_PREFIX = "plugin-state:"
# Before the plugin's name, in the key of a row that the whole session shares.
_SHARED_PREFIX = "plugin:"
# A plugin's own key that starts with this stays with the session when it is forked.
NOT_IN_FORKS = "not-in-forks:"


def is_plugin_row(key: Any) -> bool:
    """Whether a key of the ``state`` table is one that a plugin's row has."""
    if not isinstance(key, str):
        return False
    if key.startswith(PLUGIN_STATE_PREFIX):
        return True
    _, plugin, own = (*key.split(":", 2), "", "")[:3]
    return key.startswith(_SHARED_PREFIX) and bool(plugin and own)


def plugin_state_prefix(agent_name: str) -> str:
    """Return the persisted key prefix for one creature's plugin state."""
    return f"{PLUGIN_STATE_PREFIX}[{json.dumps(agent_name)},"


def stays_when_forked(key: str) -> bool:
    """Whether a fork of the session begins without the row ``key``."""
    return plugin_and_key(key)[1].startswith(NOT_IN_FORKS)


def plugin_and_key(row: str) -> tuple[str, str]:
    """The plugin and its own key of a ``row`` of one creature, else two empty words."""
    if not row.startswith(PLUGIN_STATE_PREFIX):
        return "", ""
    try:
        *_, plugin, own = json.loads(row.removeprefix(PLUGIN_STATE_PREFIX))
    except (TypeError, ValueError):
        return "", ""
    return str(plugin), str(own)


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
