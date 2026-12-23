"""Keys of creature-owned plugin state in the ``state`` table."""

import json
from collections.abc import Iterable

PLUGIN_STATE_PREFIX = "plugin-state:"
# A plugin's own key that starts with this stays with the session when it is forked.
NOT_IN_FORKS = "not-in-forks:"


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
