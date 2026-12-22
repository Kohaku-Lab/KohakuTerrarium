"""Keys of creature-owned plugin state in the ``state`` table."""

import json
from collections.abc import Iterable

PLUGIN_STATE_PREFIX = "plugin-state:"


def plugin_state_prefix(agent_name: str) -> str:
    """Return the persisted key prefix for one creature's plugin state."""
    return f"{PLUGIN_STATE_PREFIX}[{json.dumps(agent_name)},"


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
