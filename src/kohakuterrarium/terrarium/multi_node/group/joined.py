"""A graph on several machines as one, so that the group tools' rules apply to it."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from kohakuterrarium.core.config.types import SpawnConfig
from kohakuterrarium.terrarium.graph.part import join_parts
from kohakuterrarium.terrarium.graph.topology import (
    ChannelInfo,
    GraphTopology,
    TopologyState,
    find_components,
)
from kohakuterrarium.terrarium.spawn.budget import Place
from kohakuterrarium.terrarium.tools.context import GroupContext


@dataclass
class Member:
    """A creature as its machine describes it; reads like a live one."""

    creature_id: str
    name: str
    machine: str
    graph_id: str
    status: str = ""
    is_privileged: bool = False
    is_guest: bool = False
    parent_creature_id: str | None = None
    former_names: list[str] = field(default_factory=list)
    former_ids: list[str] = field(default_factory=list)
    config: Mapping[str, str] = field(default_factory=dict)
    generation: int = 1
    spawn: SpawnConfig = field(default_factory=SpawnConfig)
    #: What its own machine shows in its chat after the call.
    cards: list[dict[str, Any]] = field(default_factory=list)


def joined_context(
    parts: Iterable[Mapping[str, Any]], caller_id: str
) -> GroupContext | None:
    """The context of a group tool call on the whole graph.

    Each part names its ``machine``. The members are :class:`Member`, and the
    engine knows only them and the graph.
    """
    parts = list(parts)
    graph = joined_graph(parts)
    members = {
        one["creature_id"]: _member(part, one, graph)
        for part in parts
        for one in part["creatures"]
    }
    if caller_id not in members:
        return None
    topology = TopologyState(
        graphs={graph.graph_id: graph},
        creature_to_graph=dict.fromkeys(members, graph.graph_id),
    )
    engine = SimpleNamespace(
        _topology=topology,
        _creatures=members,
        get_creature=members.__getitem__,
        # A member names the graph of its own part.
        get_graph=lambda _graph_id: graph,
    )
    return GroupContext(engine=engine, caller=members[caller_id], graph=graph)


def _member(
    part: Mapping[str, Any], one: Mapping[str, Any], graph: GraphTopology
) -> Member:
    """One creature of a part; without a known place it counts as a first one."""
    place = Place.from_dict(one["place"]) if one.get("place") else None
    return Member(
        creature_id=one["creature_id"],
        name=one["name"],
        machine=part["machine"],
        graph_id=part["graph_id"],
        status=one["status"],
        is_privileged=bool(one["is_privileged"]),
        is_guest=bool(one["is_guest"]),
        parent_creature_id=graph.parent_links.get(one["creature_id"]),
        former_names=list(one["former_names"]),
        former_ids=list(one["former_ids"]),
        config={"name": one["config_name"]},
        generation=place.generation if place else 1,
        spawn=place.spawn if place else SpawnConfig(),
    )


def ids_now(creatures: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """The id each creature has now, by that id and by those of earlier runs."""
    creatures = list(creatures)
    now = {old: one["creature_id"] for one in creatures for old in one["former_ids"]}
    return now | {one["creature_id"]: one["creature_id"] for one in creatures}


def joined_graph(
    parts: Iterable[Mapping[str, Any]], held: Mapping[str, str] | None = None
) -> GraphTopology:
    """The parts of a team as one connected graph.

    What nothing but the team holds together gets a common member group. With
    ``held``, the member groups of the graph from before a change, the graph falls
    apart where the change cut it.
    """
    parts = list(parts)
    whole = join_parts(parts)
    creatures = {one["creature_id"]: one for one in whole["creatures"]}
    now = ids_now(creatures.values())
    graph = GraphTopology(
        graph_id=min((part["graph_id"] for part in parts), default=""),
        creature_ids=creatures.keys(),
        channels={
            channel["name"]: ChannelInfo(
                channel["name"],
                channel.get("description") or "",
                creator=now.get(channel.get("creator")),
                closed=bool(channel.get("closed")),
                attention=channel.get("attention"),
            )
            for channel in whole["channels"]
        },
        listen_edges=_edges(whole["channels"], "listeners"),
        send_edges=_edges(whole["channels"], "senders"),
        parent_links={
            cid: now[one["parent_id"]]
            for cid, one in creatures.items()
            if one["parent_id"] in now
        },
        member_groups={
            cid: one["member_group"]
            for cid, one in creatures.items()
            if one.get("member_group")
        },
        guests={cid for cid, one in creatures.items() if one["is_guest"]},
        max_creatures=planned_size(parts),
    )
    if held is None:
        _hold_together(graph)
    else:
        graph.member_groups |= {c: k for c, k in held.items() if c in creatures}
    return graph


def planned_size(parts: Iterable[Mapping[str, Any]]) -> int:
    """How many creatures the recipe of a team plans for; 0 when none says."""
    return max((part.get("max_creatures") or 0 for part in parts), default=0)


def _hold_together(graph: GraphTopology) -> None:
    """Put one creature of each loose piece, and who is grouped with it, in one group."""
    pieces = find_components(graph)
    if len(pieces) < 2:
        return
    groups, team = graph.member_groups, f"team {graph.graph_id}"
    ends = [min(p, key=lambda cid: cid in graph.guests) for p in pieces]
    joined = {groups[end] for end in ends if end in groups}
    for cid, key in groups.items():
        if key in joined:
            groups[cid] = team
    groups |= dict.fromkeys(ends, team)


def _edges(channels: list[dict[str, Any]], role: str) -> dict[str, set[str]]:
    edges: dict[str, set[str]] = {}
    for channel in channels:
        for creature_id in channel[role]:
            edges.setdefault(creature_id, set()).add(channel["name"])
    return edges


__all__ = ["Member", "ids_now", "joined_context", "joined_graph", "planned_size"]
