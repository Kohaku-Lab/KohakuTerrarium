"""Change or remove a channel on every machine its graph runs on.

A machine that is away when a channel is removed drops it when its part runs again.
"""

from collections.abc import Awaitable, Callable, Collection
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.graph.topology import ChannelInfo, TopologyDelta
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.away.deleted_channels import DeletedChannel
from kohakuterrarium.terrarium.multi_node.channels.reading import cluster_members_for
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts
from kohakuterrarium.terrarium.multi_node.group.settle import settle
from kohakuterrarium.terrarium.multi_node.record import changing_teams, record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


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
    record = record_of(service)
    async with changing_teams(service):
        team = record.team_of(service, graph_id)
        absent = team - graph_homes(service).keys() - {graph_id}
        whole = await gather_parts(service, team) if absent else []
        members = cluster_members_for(service, graph_id)
        parts = await gather_parts(service, [sid for _node, sid in members])
        deltas, failed = await _each_holder(
            service,
            graph_id,
            name,
            lambda worker, sid: worker.remove_channel(sid, name),
        )
        if deltas:
            note_deleted(service, graph_id, name, whole, absent)
        if len(members) < 2:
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


def note_deleted(
    service: "MultiNodeTerrariumService",
    graph_id: str,
    name: str,
    parts: list[dict[str, Any]],
    absent: Collection[str],
) -> None:
    """Have the ``absent`` graphs of a team delete a channel once they run again."""
    record, users = record_of(service), frozenset(_users(parts, name))
    team = frozenset(record.team_of(service, graph_id))
    for away in absent:
        record.deleted_channels.add(DeletedChannel(away, name, users, team))


async def drop_deleted_channels(service: "MultiNodeTerrariumService") -> bool:
    """Remove from parts that run again what their team deleted; whether any was."""
    notes = record_of(service).deleted_channels
    if not notes:
        return False
    await service.list_creatures()
    dropped = False
    for note in notes.of(graph_homes(service)):
        try:
            dropped |= await _drop(service, note)
        except Exception as exc:
            logger.warning(
                "a deleted channel is still there",
                graph_id=note.graph_id,
                channel=note.name,
                error=str(exc),
            )
        else:
            notes.settle(note)
    return dropped


def _users(parts: list[dict[str, Any]], name: str) -> set[str]:
    """The creatures that listen to or send on a channel."""
    return {
        creature_id
        for part in parts
        for channel in part["channels"]
        if channel["name"] == name
        for creature_id in (*channel["listeners"], *channel["senders"])
    }


def _with_channel(
    part: dict[str, Any], name: str, users: Collection[str]
) -> dict[str, Any]:
    """A part as it was while its ``users`` were still on the channel."""
    here = sorted({one["creature_id"] for one in part["creatures"]} & set(users))
    if not here or _users([part], name):
        return part
    channel = {"name": name, "listeners": here, "senders": here}
    return {**part, "channels": [*part["channels"], channel]}


async def _drop(service: "MultiNodeTerrariumService", note: DeletedChannel) -> bool:
    """Remove a channel from one part, unless the others have one of that name again."""
    graph_id, name = note.graph_id, note.name
    async with service._cluster_lock():
        homes = graph_homes(service)
        members = cluster_members_for(service, graph_id)
        # A host that was started again may not know the team yet.
        team = {(homes[sid], sid) for sid in note.team if sid in homes}
        others = [one for one in sorted({*members, *team}) if one[1] != graph_id]
        listed = await ask_each(
            (sid, service.service_for(node).list_channels(sid)) for node, sid in others
        )
        for _sid, channels in listed:
            if isinstance(channels, BaseException):
                raise channels
            if name in {channel.name for channel in channels}:
                return False
        worker = service.service_for(homes[graph_id])
        if name not in {one.name for one in await worker.list_channels(graph_id)}:
            return False
        parts = await gather_parts(service, [sid for _node, sid in members])
        delta = await worker.remove_channel(graph_id, name)
        record = record_of(service)
        record.unheard -= {
            bridge
            for bridge in record.unheard
            if bridge.channel == name
            and graph_id in (bridge.hearer[1], bridge.sender[1])
        }
        if len(members) > 1:
            before = [_with_channel(part, name, note.users) for part in parts]
            await settle(service, before, delta.new_graph_ids)
    return True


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
        if node in service._remotes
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


__all__ = [
    "drop_deleted_channels",
    "note_deleted",
    "remove_channel",
    "update_channel",
]
