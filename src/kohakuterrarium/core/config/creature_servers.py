"""Which MCP servers one creature has: :func:`servers_of` joins the places they are in.

From the widest to the narrowest: the servers for every creature, those of the project,
of the config of the creature, of the session, and of this creature in it. The narrower
one goes before for a name. ``enabled: false`` turns a server off; an entry that names
only the server and that switch is about the one of this name below it.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.core.config.mcp_shapes import is_entry, known_entry

# Where a server of a creature is from, which is also for whom it is.
EVERYONE = "everyone"
PROJECT = "project"
CONFIG = "config"
SESSION = "session"
CREATURE = "creature"

# In the config of a running creature: the entry is not from its files, but from the
# session it is in (``SESSION``) or given to it alone (``CREATURE``).
ADDED = "added_here"
# Of an entry of the session: which one it is, when it was changed, and that it is gone.
SHARED_ID, SHARED_AT, GONE = "shared_id", "shared_at", "gone"
_NO_FIELDS = ("enabled", ADDED, SHARED_ID, SHARED_AT, GONE)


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
    config: Any,
    switches: Mapping[str, bool] | None = None,
    project: Iterable[Any] = (),
) -> dict[str, CreatureServer]:
    """The servers of a creature by name, those that are off among them.

    ``project`` are the entries of the project it works in; ``switches`` are what the
    user chose for this creature. A switch of a server that nobody describes counts
    for nothing.
    """
    own = own_entries(config)
    layers = (
        (EVERYONE, getattr(config, "mcp_registry", None) or ()),
        (PROJECT, project),
        (CONFIG, in_files(own)),
        (SESSION, _added(own, SESSION)),
        (CREATURE, _added(own, CREATURE)),
    )
    found: dict[str, CreatureServer] = {}
    for source, entries in layers:
        for entry in entries:
            if not isinstance(entry, Mapping) or entry.get(GONE):
                continue
            name = str(entry.get("name") or "")
            if not is_switch(entry):
                found[name] = CreatureServer(name, plain(entry), source, _is_on(entry))
            elif name in found:
                found[name] = replace(found[name], enabled=_is_on(entry))
    for name in found.keys() & (switches or {}).keys():
        found[name] = replace(found[name], enabled=switches[name])
    return found


def plain(entry: Mapping[str, Any]) -> dict[str, Any]:
    """How the server of an entry is reached, without what KT notes in it."""
    return {key: value for key, value in entry.items() if key not in _NO_FIELDS}


def _is_on(entry: Mapping[str, Any]) -> bool:
    return known_entry(dict(entry)).get("enabled", True) is not False


def own_entries(config: Any) -> list[Any]:
    """The entries of ``mcp_servers`` that are not simply a server for every creature."""
    shared = getattr(config, "mcp_registry", None) or ()
    listed = getattr(config, "mcp_servers", None) or ()
    return [one for one in listed if one not in shared]


def in_files(entries: Iterable[Any]) -> list[Any]:
    """The entries that the files of a creature gave it."""
    return [one for one in entries if not _was_added(one)]


def added_here(entries: Iterable[Any]) -> list[Any]:
    """The entries that somebody added to the running creature."""
    return [one for one in entries if _was_added(one)]


def of_session(entries: Iterable[Any]) -> list[Any]:
    """The entries that everybody in the session has, those that are gone included."""
    return _added(entries, SESSION)


def _added(entries: Iterable[Any], where: str) -> list[Any]:
    return [one for one in added_here(entries) if one[ADDED] == where]


def _was_added(entry: Any) -> bool:
    return isinstance(entry, Mapping) and bool(entry.get(ADDED))


__all__ = [
    "ADDED",
    "CONFIG",
    "CREATURE",
    "EVERYONE",
    "GONE",
    "PROJECT",
    "SESSION",
    "SHARED_AT",
    "SHARED_ID",
    "CreatureServer",
    "added_here",
    "completed",
    "in_files",
    "is_switch",
    "of_session",
    "own_entries",
    "plain",
    "servers_of",
]
