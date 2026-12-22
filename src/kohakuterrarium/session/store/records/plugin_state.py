"""Keys of creature-owned plugin state in the ``state`` table."""

import json

PLUGIN_STATE_PREFIX = "plugin-state:"


def plugin_state_prefix(agent_name: str) -> str:
    """Return the persisted key prefix for one creature's plugin state."""
    return f"{PLUGIN_STATE_PREFIX}[{json.dumps(agent_name)},"
