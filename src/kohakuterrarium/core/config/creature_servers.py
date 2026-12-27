"""Which MCP servers one creature has: those for every creature, its own, its switches.

``enabled: false`` in an entry of ``mcp_servers`` turns a server off. An entry that
names only the server and that switch is about the one of this name below it: in the
config it builds on, or among the servers for every creature.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.config.mcp_shapes import is_entry, known_entry

# Where a server of a creature is from.
EVERYONE = "everyone"
CONFIG = "config"
SESSION = "session"

# In the config of a running creature: the entry was added there, not in its files.
ADDED = "added_here"
_NO_FIELDS = ("enabled", ADDED)


@dataclass(frozen=True)
class CreatureServer:
    """One server of a creature: its connection ``entry``, whence, and whether it is on."""

    name: str
    entry: dict[str, Any]
    source: str
    enabled: bool = True


def is_switch(entry: Any) -> bool:
    """Whether an entry turns a server on or off that another place describes."""
    return isinstance(entry, Mapping) and "enabled" in entry and not is_entry(entry)


def completed(below: Iterable[Any], entries: list[Any]) -> list[Any]:
    """``entries`` where each switch of a server in ``below`` says all of that server."""
    known = {one.get("name"): one for one in below if isinstance(one, Mapping)}
    return [
        {**known.get(one.get("name"), {}), **one} if is_switch(one) else one
        for one in entries
    ]


def servers_of(
    config: Any, switches: Mapping[str, bool] | None = None
) -> dict[str, CreatureServer]:
    """The servers of a creature by name, those that are off among them.

    ``switches`` are what the user chose for this creature; they go before its config.
    A switch of a server that nobody describes counts for nothing.
    """
    shared = {
        one.get("name"): one for one in getattr(config, "mcp_registry", None) or ()
    }
    found: dict[str, CreatureServer] = {}
    for entry in getattr(config, "mcp_servers", None) or ():
        if not isinstance(entry, Mapping):
            continue
        name = entry.get("name")
        source = _source(entry, shared.get(name))
        if is_switch(entry):
            if name not in shared:
                continue
            entry = {**shared[name], "enabled": entry["enabled"]}
            source = EVERYONE
        name = str(name or "")
        found[name] = CreatureServer(
            name=name,
            entry={k: v for k, v in entry.items() if k not in _NO_FIELDS},
            source=source,
            enabled=_is_on(entry),
        )
    chosen = switches or {}
    return {
        name: CreatureServer(name, one.entry, one.source, chosen.get(name, one.enabled))
        for name, one in found.items()
    }


def _source(entry: Mapping[str, Any], shared: Any) -> str:
    if entry.get(ADDED):
        return SESSION
    return EVERYONE if entry == shared else CONFIG


def _is_on(entry: Mapping[str, Any]) -> bool:
    return known_entry(dict(entry)).get("enabled", True) is not False


def own_entries(config: Any) -> list[Any]:
    """The entries of ``mcp_servers`` that are not simply a server for every creature."""
    shared = config.mcp_registry or ()
    return [one for one in config.mcp_servers or () if one not in shared]


def in_files(entries: Iterable[Any]) -> list[Any]:
    """The entries that the files of a creature gave it."""
    return [one for one in entries if not _was_added(one)]


def added_here(entries: Iterable[Any]) -> list[Any]:
    """The entries that somebody added to the running creature."""
    return [one for one in entries if _was_added(one)]


def _was_added(entry: Any) -> bool:
    return isinstance(entry, Mapping) and bool(entry.get(ADDED))


__all__ = [
    "ADDED",
    "CONFIG",
    "EVERYONE",
    "SESSION",
    "CreatureServer",
    "added_here",
    "completed",
    "in_files",
    "is_switch",
    "own_entries",
    "servers_of",
]
