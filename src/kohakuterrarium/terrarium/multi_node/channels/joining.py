"""Put a creature on a channel of another session, wherever the two of them run."""

from functools import partial
from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.channels.reading import (
    channel_requests,
    cluster_members_for,
)
from kohakuterrarium.terrarium.multi_node.channels.replication import (
    drop_cluster_link,
    ensure_channel_replicated,
    guard_names_across,
    record_cluster_link,
)
from kohakuterrarium.terrarium.multi_node.channels.earlier import send_earlier
from kohakuterrarium.terrarium.multi_node.group.settle import change_and_settle
from kohakuterrarium.terrarium.multi_node.record import record_of

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

Place = tuple[str, str]


async def wire_from_elsewhere(
    service: "MultiNodeTerrariumService",
    graph_id: str,
    creature_id: str,
    channel: str,
    direction: str,
) -> None:
    """Join the session of a creature to that of the channel, and wire only it.

    The parts of both that are on the machine of the creature become one graph; a
    session without a part there is linked with that graph.
    """
    home = await service._resolve_home(creature_id)
    own = await service._creature_graph_id(creature_id)
    if home is None or own is None:
        raise KeyError(f"creature {creature_id!r} not found")
    team = await _parts(service, graph_id)
    wire = partial(service.wire_creature, own, creature_id, channel, direction)
    if (home, own) in team:
        await wire()
        return
    on, silent = await _channels(service, team)
    holders = [place for place in team if channel in on[place]]
    if not holders:
        missing = KeyError(f"channel {channel!r} not in session {graph_id!r}")
        raise next(iter(silent), missing)
    theirs, _silent = await _channels(service, await _parts(service, own))
    both = set().union(*on.values()) & set().union(*theirs.values())
    if both:
        raise ValueError(f"both sessions have a channel named {sorted(both)[0]!r}")
    await guard_names_across(service, *holders[0], home, own)
    here = next((gid for node, gid in team if node == home), None)
    if here is not None:
        await ensure_channel_replicated(
            service, home, here, channel, direction=direction
        )
        if direction == "listen":
            await send_earlier(service, graph_id, creature_id, channel, home)
        await change_and_settle(
            service,
            (creature_id, *await members_of(service, home, here)),
            partial(
                service.service_for(home).wire_creature,
                here,
                creature_id,
                channel,
                direction,
                join=True,
            ),
        )
        return
    record_of(service).deleted_channels.is_back(own, channel)
    await service.service_for(home).add_channel(own, channel)
    link = frozenset({holders[0], (home, own)})
    record_cluster_link(service, link)
    try:
        await wire()
    except Exception:
        drop_cluster_link(service, link)
        raise


async def _parts(service: "MultiNodeTerrariumService", graph_id: str) -> list[Place]:
    """The graphs of a session with the machine of each."""
    parts = cluster_members_for(service, graph_id)
    return parts or [(await service._resolve_graph_home(graph_id), graph_id)]


async def _channels(
    service: "MultiNodeTerrariumService", parts: list[Place]
) -> tuple[dict[Place, set[str]], list[BaseException]]:
    """The names of the channels in each part, none for one that does not answer, and
    why these do not."""
    answers = await ask_each(channel_requests(service, parts))
    found: dict[Place, set[str]] = {place: set() for place in parts}
    silent = []
    for place, channels in answers:
        if isinstance(channels, BaseException):
            silent.append(channels)
        else:
            found[place] = {one.name for one in channels}
    return found, silent


async def members_of(
    service: "MultiNodeTerrariumService", node: str, graph_id: str
) -> list[str]:
    """The ids of the creatures that a graph has on one machine."""
    listed = await service.service_for(node).list_creatures()
    return [one.creature_id for one in listed if one.graph_id == graph_id]


__all__ = ["members_of", "wire_from_elsewhere"]
