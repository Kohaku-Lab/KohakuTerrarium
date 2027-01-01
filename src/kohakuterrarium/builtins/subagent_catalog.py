"""
Builtin sub-agent catalog: pure lookup and registration.

Leaf module providing sub-agent configuration lookup without
package-level side effects. Internal code should import from here.
"""

import copy

from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.utils.deferred import load

_HERE = "kohakuterrarium.builtins.subagents"
# Where the configuration of each is; its prompt is made when it is first asked for.
_BUILTIN_CONFIGS = {
    "critic": f"{_HERE}.critic:CRITIC_CONFIG",
    "explore": f"{_HERE}.explore:EXPLORE_CONFIG",
    "fork": f"{_HERE}.fork:FORK_CONFIG",
    "memory_read": f"{_HERE}.memory_read:MEMORY_READ_CONFIG",
    "memory_write": f"{_HERE}.memory_write:MEMORY_WRITE_CONFIG",
    "summarize": f"{_HERE}.summarize:SUMMARIZE_CONFIG",
}

BUILTIN_SUBAGENTS = list(_BUILTIN_CONFIGS)


def get_builtin_subagent_config(name: str) -> SubAgentConfig | None:
    """Get a builtin sub-agent configuration by name.

    Returns a defensive copy so per-agent inline overrides never mutate the
    catalog singleton used by later agents or tests.
    """
    place = _BUILTIN_CONFIGS.get(name)
    return copy.deepcopy(load(place)) if place else None


def list_builtin_subagents() -> list[str]:
    """List all available builtin sub-agent names."""
    return BUILTIN_SUBAGENTS.copy()
