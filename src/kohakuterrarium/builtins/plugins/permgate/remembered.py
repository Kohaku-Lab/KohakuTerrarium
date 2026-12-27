"""The tools a user always allows in one session, for the gate and for an audit page.

The list belongs to the session, so it counts for each of its creatures and
their sub-agents, and is saved with it. An entry may be a pattern, as ``browser_*``, or a kind
of work with the tools of :data:`KINDS`. A yes
to a tool that runs on another computer holds there only: ``bash@dev@garden``.

Beside it stands every decision the user made, so that the parts of a team on several
machines agree: ``{tool: [number, allowed]}``, where the higher number is the newer one.
"""

from collections.abc import Iterable, MutableMapping
from typing import Any

from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import limits_of

_vouch_allowed = deferred("kohakuterrarium.session.own.allowed:vouch_allowed")

_ALLOWED = "allowed"
_DECIDED = "decided"

# What a yes to one of these tools holds for: all of them, under one name.
KINDS = {
    "change_files": frozenset({"edit", "multi_edit", "notebook_edit", "write"}),
}

Decisions = dict[str, list]


def context_of(agent: Any) -> PluginContext:
    """The source that the functions below take for a running ``agent``."""
    name = getattr(getattr(agent, "config", None), "name", "")
    return PluginContext(agent_name=name, _host_agent=agent, _plugin_name="permgate")


def allowed_tools(source: PluginContext | MutableMapping[str, Any]) -> list[str]:
    """The always allowed tools of a session.

    ``source`` is the context of one of its running creatures, or the
    ``state`` of its store when nothing of it runs.
    """
    return list(_read(source, _ALLOWED) or [])


def decisions(source: PluginContext | MutableMapping[str, Any]) -> Decisions:
    """What the user decided about each tool of a session, taken back ones included."""
    older = {tool: [0, True] for tool in allowed_tools(source)}
    return older | dict(_read(source, _DECIDED) or {})


def join(
    source: PluginContext | MutableMapping[str, Any], parts: Iterable[Decisions]
) -> bool:
    """Take in what was decided on other machines; whether it changed something.

    Of two decisions with one number, the one that has the user asked again counts.
    """
    known = decisions(source)
    joined = dict(known)
    for part in parts:
        for tool, (number, allowed) in part.items():
            mine = joined.get(tool)
            if mine is None or (number, not allowed) > (mine[0], not mine[1]):
                joined[tool] = [number, allowed]
    if joined == known:
        return False
    _save(source, joined)
    return True


def at_place(tool: str, base: str) -> str:
    """The entry for ``tool`` where it runs: at the place ``base``, or here without one."""
    return f"{tool}@{base}" if base else tool


def kind_of(tool: str) -> str:
    """The entry that an "Always allow" about ``tool`` makes: its kind, or itself."""
    return next((kind for kind, tools in KINDS.items() if tool in tools), tool)


def covers(allowed: Iterable[str], tool: str, base: str = "") -> bool:
    """Whether one of the ``allowed`` names, kinds or ``family_*`` is about ``tool``
    where it runs, as in :func:`at_place`."""
    for one in allowed:
        name, _, where = one.partition("@")
        family = name.endswith("_*") and tool.startswith(name[:-1])
        kind = tool in KINDS.get(name, ())
        if where == base and (tool == name or family or kind):
            return True
    return False


def allow(source: PluginContext | MutableMapping[str, Any], tool: str) -> bool:
    """Always allow ``tool``; False when the session has no place to keep it."""
    _decide(source, tool, True)
    return tool in allowed_tools(source)


def take_back(source: PluginContext | MutableMapping[str, Any], tool: str) -> bool:
    """Ask about ``tool`` again; False when it was not on the list."""
    if tool not in allowed_tools(source):
        return False
    _decide(source, tool, False)
    return True


def _decide(
    source: PluginContext | MutableMapping[str, Any], tool: str, allowed: bool
) -> None:
    known = decisions(source)
    number = max((one for one, _ in known.values()), default=0) + 1
    _save(source, {**known, tool: [number, allowed]})


def _read(source: PluginContext | MutableMapping[str, Any], key: str) -> Any:
    if isinstance(source, PluginContext):
        return source.get_session_state(key)
    return source.get(f"plugin:permgate:{key}")


def _save(source: PluginContext | MutableMapping[str, Any], decided: Decisions) -> None:
    allowed = sorted(tool for tool, (_, yes) in decided.items() if yes)
    for key, value in ((_DECIDED, decided), (_ALLOWED, allowed)):
        if isinstance(source, PluginContext):
            source.set_session_state(key, value)
        else:
            source[f"plugin:permgate:{key}"] = value
    if isinstance(source, PluginContext) and source.session_store is not None:
        limited = limits_of(source.host_agent) is not None
        _vouch_allowed(source.session_store, allowed, limited=limited)


__all__ = [
    "KINDS",
    "allow",
    "allowed_tools",
    "at_place",
    "context_of",
    "covers",
    "decisions",
    "join",
    "kind_of",
    "take_back",
]
