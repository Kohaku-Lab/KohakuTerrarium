"""Change or remove a channel on every machine its graph runs on."""

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.graph.topology import ChannelInfo, TopologyDelta
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.channels import cluster_members_for
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts
from kohakuterrarium.terrarium.multi_node.group.settle import settle

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )


async def update_channel(
    service: "MultiNodeTerrariumService", graph_id: str, name: str, **changes: Any
) -> ChannelInfo:
    """Change the channel's description, or close or open it."""
    answers, failed = await _each_holder(
        service,
        graph_id,
        name,
        lambda worker, sid: worker.update_channel(sid, name, **changes),
    )
    if failed:
        raise failed[0]
    return answers[0]


async def remove_channel(
    service: "MultiNodeTerrariumService", graph_id: str, name: str
) -> TopologyDelta:
    """Remove the channel; parts that only it held together are apart afterwards."""
    async with service._cluster_lock():
        members = cluster_members_for(service, graph_id)
        parts = await gather_parts(service, [sid for _node, sid in members])
        deltas, failed = await _each_holder(
            service,
            graph_id,
            name,
            lambda worker, sid: worker.remove_channel(sid, name),
        )
        if not members:
            if failed:
                raise failed[0]
            return deltas[0]
        left = {gid for delta in deltas for gid in delta.new_graph_ids}
        settled = await settle(service, parts, left)
        if failed:
            raise failed[0]
    split = len(settled.groups) > 1 or any(delta.kind == "split" for delta in deltas)
    return TopologyDelta(
        kind="split" if split else "nothing",
        old_graph_ids=[gid for delta in deltas for gid in delta.old_graph_ids],
        new_graph_ids=[gid for delta in deltas for gid in delta.new_graph_ids],
        affected_creatures={c for d in deltas for c in d.affected_creatures},
    )


async def _each_holder(
    service: "MultiNodeTerrariumService",
    graph_id: str,
    name: str,
    change: Callable[[Any, str], Awaitable[Any]],
) -> tuple[list[Any], list[BaseException]]:
    """Make a change on each connected machine that has the channel.

    Where none has it the graph's own machine is asked, which says what is wrong.
    """
    members = [
        (service.service_for(node), sid)
        for node, sid in cluster_members_for(service, graph_id)
        if node in service.connected_nodes()
    ]
    listed = await ask_each((one, one[0].list_channels(one[1])) for one in members)
    holders = [
        one
        for one, channels in listed
        if isinstance(channels, BaseException) or name in {c.name for c in channels}
    ]
    if not holders:
        home = await service._resolve_graph_home(graph_id)
        holders = [(service.service_for(home), graph_id)]
    answers = [answer for _, answer in await ask_each((h, change(*h)) for h in holders)]
    failed = [answer for answer in answers if isinstance(answer, BaseException)]
    return [answer for answer in answers if answer not in failed], failed


__all__ = ["remove_channel", "update_channel"]
