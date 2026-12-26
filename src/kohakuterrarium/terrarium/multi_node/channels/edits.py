"""Change or remove a channel on every machine its graph runs on.

A machine that is away when a channel is removed drops it when its part runs again.
"""

from collections.abc import Awaitable, Callable, Collection
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.graph.topology import ChannelInfo, TopologyDelta
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.away.deleted_channels import DeletedChannel
from kohakuterrarium.terrarium.multi_node.channels.reading import (
    channel_requests,
    cluster_members_for,
    has,
)
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts
from kohakuterrarium.terrarium.multi_node.group.settle import settle
from kohakuterrarium.terrarium.multi_node.late import NotYetError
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
    answers, failed, _late = await _each_holder(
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
    """Remove the channel; parts that only it held together are apart afterwards.

    A machine that answers late and has nobody on the channel drops it by itself.
    """
    record = record_of(service)
    async with changing_teams(service):
        team = record.team_of(service, graph_id)
        absent = team - graph_homes(service).keys() - {graph_id}
        whole = await gather_parts(service, team) if absent else []
        members = cluster_members_for(service, graph_id)
        needed = _machines_on(service, members, name)
        sids = [sid for _node, sid in members]
        parts = await gather_parts(service, sids, needed=needed)
        deltas, failed, late = await _each_holder(
            service,
            graph_id,
            name,
            lambda worker, sid: worker.remove_channel(sid, name),
            needed=needed,
        )
        if deltas:
            note_deleted(service, graph_id, name, whole or parts, absent | late)
        if len(members) < 2:
            if failed:
                raise failed[0]
            return deltas[0]
        left = {gid for delta in deltas for gid in delta.new_graph_ids}
        settled = await settle(service, parts, left, needed=needed)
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


def _machines_on(
    service: "MultiNodeTerrariumService", members: list[tuple[str, str]], name: str
) -> set[str]:
    """The machines with a creature on a channel, as far as they listed them."""
    known = record_of(service).creatures
    return {
        node
        for node, sid in members
        for one in known.get(node, ())
        if one.graph_id == sid and name in (*one.listen_channels, *one.send_channels)
    }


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
    """Remove a channel from one part, unless the others have one of that name again.

    False when it stays; what somebody else did meanwhile counts as done.
    """
    graph_id, name = note.graph_id, note.name
    # Asked before the lock, which other changes of teams wait for.
    worker = service.service_for(graph_homes(service)[graph_id])
    if name not in {one.name for one in await worker.list_channels(graph_id)}:
        # Whoever removed it settles the team before the lock is free again.
        async with service._cluster_lock():
            return True
    async with service._cluster_lock():
        if not record_of(service).deleted_channels.has(note):
            return True
        homes = graph_homes(service)
        members = cluster_members_for(service, graph_id)
        # A host that was started again may not know the team yet.
        team = {(homes[sid], sid) for sid in note.team if sid in homes}
        # Whoever has still to delete it as well does not have it again.
        deleting = {
            one.graph_id
            for one in record_of(service).deleted_channels.of(homes)
            if one.name == name
        }
        others = [one for one in sorted({*members, *team}) if one[1] not in deleting]
        for _place, channels in await ask_each(channel_requests(service, others)):
            if isinstance(channels, BaseException):
                raise channels
            if has(name, channels):
                return False
        worker = service.service_for(homes[graph_id])
        if name not in {one.name for one in await worker.list_channels(graph_id)}:
            return True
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
    needed: Collection[str] | None = None,
) -> tuple[list[Any], list[BaseException], set[str]]:
    """Make a change on each connected machine that has the channel.

    Where none has it the graph's own machine is asked, which says what is wrong.
    The third are the graphs of machines that did not say yet whether they have it:
    without ``needed`` everybody is waited for, else only these machines.
    """
    late = record_of(service).late

    def channels_of(node: str, sid: str) -> Awaitable[Any]:
        request = service.service_for(node).list_channels(sid)
        waits = needed is None or node in needed
        return request if waits else late.ask(node, request)

    listed = await ask_each(
        (one, channels_of(*one))
        for one in cluster_members_for(service, graph_id)
        if one[0] in service._remotes
    )
    holders, untold = [], set()
    for (node, sid), channels in listed:
        if isinstance(channels, NotYetError):
            untold.add((node, sid))
        elif isinstance(channels, BaseException) or name in {c.name for c in channels}:
            holders.append((service.service_for(node), sid))
    if not holders and untold:
        holders = [(service.service_for(node), sid) for node, sid in sorted(untold)]
        untold = set()
    if not holders:
        home = await service._resolve_graph_home(graph_id)
        holders = [(service.service_for(home), graph_id)]
    answers = [answer for _, answer in await ask_each((h, change(*h)) for h in holders)]
    failed = [answer for answer in answers if isinstance(answer, BaseException)]
    done = [answer for answer in answers if answer not in failed]
    return done, failed, {sid for _node, sid in untold}


__all__ = [
    "drop_deleted_channels",
    "note_deleted",
    "remove_channel",
    "update_channel",
]
