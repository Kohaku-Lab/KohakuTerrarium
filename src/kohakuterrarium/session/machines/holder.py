"""Which machine continues a saved session, and which ones did before."""

from collections.abc import Mapping, MutableMapping
from typing import Any

from kohakuterrarium.utils.config_dir import MIRRORED_SESSIONS

HOST_NODE = "_host"
NODE_KEY = _NOW = "on_node"
_BEFORE = "former_nodes"
_ENDS = "former_ends"
# Records of deleted pearls that the machine of the session has yet to write.
HIDDEN_PEARLS = "hidden_pearls"

# Beside the own sessions of a host: its copies of those that other machines run.
MIRROR_FOLDER = MIRRORED_SESSIONS

# What only the host says about its saved sessions.
MACHINE_KEYS = (_NOW, _BEFORE, _ENDS, HIDDEN_PEARLS)
# The sessions on other machines that are one team with this one; empty: it left one.
TEAM_KEY = "cluster_members"
# Channel -> the machines that heard it of this session and in which of theirs, also
# while it does not run.
HEARD_BY_KEY = "heard_by"
# By key, a mark of what the machine of the session last told (``told``).
TOLD_KEY = "told_by_machine"
# What the host never takes from a worker.
HOST_KEYS = (*MACHINE_KEYS, TEAM_KEY, TOLD_KEY)


def given_to(
    meta: Mapping[str, Any], node: str, ends: Mapping[str, int] | None = None
) -> dict[str, Any]:
    """The metadata of a saved session that ``node`` continues from now on.

    ``ends`` counts the events of each namespace that the session had until then.
    """
    before = [one for one in workers_of(meta) if one != node]
    known = {**(meta.get(_ENDS) or {}), meta.get(_NOW): ends}
    kept = {one: dict(known[one]) for one in before if known.get(one) is not None}
    return {_NOW: node, _BEFORE: before, _ENDS: kept}


def is_of_worker(meta: Mapping[str, Any]) -> bool:
    """Whether a worker has a saved session."""
    return bool(meta.get(_NOW)) and meta.get(_NOW) != HOST_NODE


def take_from_worker(
    meta: MutableMapping[str, Any], ends: Mapping[str, int] | None
) -> None:
    """Have a session name this computer from now on, without its former team."""
    meta.update(given_to(meta, HOST_NODE, ends))
    meta[TEAM_KEY] = []


def ends_left_by(meta: Mapping[str, Any], node: str) -> dict[str, int] | None:
    """What the session had when another machine took it from ``node``, if known."""
    return (meta.get(_ENDS) or {}).get(node)


def recorded_by_workers(meta: Mapping[str, Any], agent: str) -> int | None:
    """How many events ``agent`` had when a worker last had the session.

    None while one has it, 0 when that is not known.
    """
    if is_of_worker(meta):
        return None
    ends = (meta.get(_ENDS) or {}).values()
    return max((known.get(agent, 0) for known in ends if known), default=0)


def workers_of(meta: Mapping[str, Any]) -> list[str]:
    """The workers that have a copy of a session, the one that continues it first."""
    found = [meta.get(_NOW), *(meta.get(_BEFORE) or ())]
    return [one for one in dict.fromkeys(found) if one and one != HOST_NODE]


__all__ = [
    "HEARD_BY_KEY",
    "HIDDEN_PEARLS",
    "HOST_KEYS",
    "HOST_NODE",
    "MACHINE_KEYS",
    "NODE_KEY",
    "TEAM_KEY",
    "TOLD_KEY",
    "ends_left_by",
    "given_to",
    "is_of_worker",
    "recorded_by_workers",
    "take_from_worker",
    "workers_of",
]
