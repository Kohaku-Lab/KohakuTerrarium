"""The tools a user always allows in one session, for the gate and for an audit page.

The list belongs to the session, so it counts for each of its creatures and
their sub-agents, and is saved with it. An entry may be a pattern, as ``browser_*``.
"""

from collections.abc import Iterable, MutableMapping
from typing import Any

from kohakuterrarium.modules.plugin.base import PluginContext

_ALLOWED = "allowed"
_STATE_KEY = f"plugin:permgate:{_ALLOWED}"


def context_of(agent: Any) -> PluginContext:
    """The source that the functions below take for a running ``agent``."""
    return PluginContext(_host_agent=agent, _plugin_name="permgate")


def allowed_tools(source: PluginContext | MutableMapping[str, Any]) -> list[str]:
    """The always allowed tools of a session.

    ``source`` is the context of one of its running creatures, or the
    ``state`` of its store when nothing of it runs.
    """
    if isinstance(source, PluginContext):
        return list(source.get_session_state(_ALLOWED) or [])
    return list(source.get(_STATE_KEY) or [])


def covers(allowed: Iterable[str], tool: str) -> bool:
    """Whether one of the ``allowed`` names, or ``family_*``, is about ``tool``."""
    return any(
        tool == one or (one.endswith("_*") and tool.startswith(one[:-1]))
        for one in allowed
    )


def allow(source: PluginContext | MutableMapping[str, Any], tool: str) -> bool:
    """Always allow ``tool``; False when the session has no place to keep it."""
    _save(source, sorted({*allowed_tools(source), tool}))
    return tool in allowed_tools(source)


def take_back(source: PluginContext | MutableMapping[str, Any], tool: str) -> bool:
    """Ask about ``tool`` again; False when it was not on the list."""
    known = allowed_tools(source)
    if tool not in known:
        return False
    _save(source, [name for name in known if name != tool])
    return True


def _save(source: PluginContext | MutableMapping[str, Any], tools: list[str]) -> None:
    if isinstance(source, PluginContext):
        source.set_session_state(_ALLOWED, tools)
    else:
        source[_STATE_KEY] = tools


__all__ = ["allow", "allowed_tools", "context_of", "covers", "take_back"]
