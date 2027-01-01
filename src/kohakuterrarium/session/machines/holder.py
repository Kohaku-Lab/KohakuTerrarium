"""Which machine continues a saved session, and which ones did before."""

import time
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
# How that was before: rows of ``ts``, until when, and the ``members`` until then.
TEAM_WAS_KEY = "cluster_was"
# When its last creature was removed; None once it runs again. The team it names is then
# the one it was a part of.
REMOVED_KEY = "removed_at"
# Channel -> the machines that heard it of this session and in which of theirs, also
# while it does not run.
HEARD_BY_KEY = "heard_by"
# By key, a mark of what the machine of the session last told (``told``).
TOLD_KEY = "told_by_machine"
# What the host never takes from a worker.
HOST_KEYS = (*MACHINE_KEYS, TEAM_KEY, TEAM_WAS_KEY, TOLD_KEY)


def given_to(
    meta: Mapping[str, Any], node: str, ends: Mapping[str, int] | None = None
) -> dict[str, Any]:
    """The metadata of a saved session that ``node`` continues from now on.

    ``ends`` counts the events of each namespace that the session had until then.
    """
    before = [one for one in workers_of(meta) if one != node]
    known = {**(meta.get(_ENDS) or {}), meta.get(_NOW): ends}
    kept = {one: dict(known[one]) for one in before if known.get(one) is not None}
    again = {REMOVED_KEY: None} if meta.get(REMOVED_KEY) else {}
    return {_NOW: node, _BEFORE: before, _ENDS: kept, **again}


def is_of_worker(meta: Mapping[str, Any]) -> bool:
    """Whether a worker has a saved session."""
    return bool(meta.get(_NOW)) and meta.get(_NOW) != HOST_NODE


def take_from_worker(
    meta: MutableMapping[str, Any], ends: Mapping[str, int] | None
) -> None:
    """Have a session name this computer from now on, without its former team."""
    meta.update(given_to(meta, HOST_NODE, ends))
    leave_team(meta)


def name_team(
    meta: MutableMapping[str, Any], members: list[dict[str, str]], at: float | None
) -> None:
    """Write whom a session names as its team since ``at``, and whom it named before.

    One whose last creature was removed goes on naming the team it was in.
    """
    before = meta.get(TEAM_KEY)
    if meta.get(REMOVED_KEY) and not members:
        return
    if (before or []) != members:
        row = {"ts": time.time() if at is None else at, "members": before or []}
        meta[TEAM_WAS_KEY] = [*(meta.get(TEAM_WAS_KEY) or ()), row]
    if members:
        meta[TEAM_KEY] = members
    elif before is not None:
        meta.pop(TEAM_KEY, None)


def leave_team(meta: MutableMapping[str, Any]) -> None:
    """Have a session go on alone."""
    runs_again(meta)
    name_team(meta, [], None)
    meta[TEAM_KEY] = []


def runs_again(meta: MutableMapping[str, Any]) -> None:
    """Have a session whose last creature was removed be like any other one."""
    if meta.get(REMOVED_KEY):
        meta[REMOVED_KEY] = None


def members_at(meta: Mapping[str, Any], moment: float) -> list[dict[str, str]]:
    """The team that a session named at ``moment``."""
    members = meta.get(TEAM_KEY) or []
    made_at = max(meta.get("merged_at") or 0.0, meta.get("split_at") or 0.0)
    for row in reversed(meta.get(TEAM_WAS_KEY) or ()):
        if row["ts"] <= moment:
            break
        # The file of a merge or a split begins without a team, which says nothing of
        # the time before it.
        if row["members"] or not row["ts"] >= made_at > moment:
            members = row["members"]
    return members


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
    "REMOVED_KEY",
    "TEAM_KEY",
    "TEAM_WAS_KEY",
    "TOLD_KEY",
    "ends_left_by",
    "given_to",
    "is_of_worker",
    "leave_team",
    "members_at",
    "name_team",
    "recorded_by_workers",
    "runs_again",
    "take_from_worker",
    "workers_of",
]
