"""A graph on several machines as one, so that the group tools' rules apply to it."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from kohakuterrarium.terrarium.graph.part import join_parts
from kohakuterrarium.terrarium.graph.topology import (
    ChannelInfo,
    GraphTopology,
    TopologyState,
)
from kohakuterrarium.terrarium.tools.context import GroupContext


@dataclass
class Member:
    """A creature as its machine describes it; reads like a live one."""

    creature_id: str
    name: str
    machine: str
    status: str = ""
    is_privileged: bool = False
    is_guest: bool = False
    parent_creature_id: str | None = None
    former_names: list[str] = field(default_factory=list)
    former_ids: list[str] = field(default_factory=list)
    config: Mapping[str, str] = field(default_factory=dict)


def joined_context(
    parts: Iterable[Mapping[str, Any]], caller_id: str
) -> GroupContext | None:
    """The context of a group tool call on the whole graph.

    Each part names its ``machine``. The members are :class:`Member`, and the
    engine knows only them and the graph.
    """
    parts = list(parts)
    members = {
        one["creature_id"]: Member(
            creature_id=one["creature_id"],
            name=one["name"],
            machine=part["machine"],
            status=one["status"],
            is_privileged=bool(one["is_privileged"]),
            is_guest=bool(one["is_guest"]),
            parent_creature_id=one["parent_id"],
            former_names=list(one["former_names"]),
            former_ids=list(one["former_ids"]),
            config={"name": one["config_name"]},
        )
        for part in parts
        for one in part["creatures"]
    }
    if caller_id not in members:
        return None
    whole = join_parts(parts)
    graph = GraphTopology(
        graph_id=min(part["graph_id"] for part in parts),
        creature_ids=members.keys(),
        channels={
            channel["name"]: ChannelInfo(
                channel["name"],
                channel.get("description") or "",
                creator=channel.get("creator"),
                closed=bool(channel.get("closed")),
            )
            for channel in whole["channels"]
        },
        listen_edges=_edges(whole["channels"], "listeners"),
        send_edges=_edges(whole["channels"], "senders"),
        parent_links={
            cid: member.parent_creature_id
            for cid, member in members.items()
            if member.parent_creature_id
        },
        guests={cid for cid, member in members.items() if member.is_guest},
    )
    topology = TopologyState(
        graphs={graph.graph_id: graph},
        creature_to_graph=dict.fromkeys(members, graph.graph_id),
    )
    engine = SimpleNamespace(_topology=topology, _creatures=members)
    return GroupContext(engine=engine, caller=members[caller_id], graph=graph)


def _edges(channels: list[dict[str, Any]], role: str) -> dict[str, set[str]]:
    edges: dict[str, set[str]] = {}
    for channel in channels:
        for creature_id in channel[role]:
            edges.setdefault(creature_id, set()).add(channel["name"])
    return edges


__all__ = ["Member", "joined_context"]
