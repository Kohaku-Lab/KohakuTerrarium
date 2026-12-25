"""Rename a channel on every machine its graph runs on.

A machine that is away renames it when its part runs again.
"""

from collections.abc import Collection, Iterable
from dataclasses import replace
from itertools import count
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import ChannelRenameError
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts, is_there
from kohakuterrarium.terrarium.multi_node.late import in_the_end
from kohakuterrarium.terrarium.multi_node.record import (
    Bridge,
    changing_teams,
    record_of,
)
from kohakuterrarium.terrarium.multi_node.renamed_channels import RenamedChannel
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )
    from kohakuterrarium.terrarium.service.dto import CreatureInfo

logger = get_logger(__name__)

_REFUSALS = (ChannelRenameError, ValueError)


async def rename_channel(
    service: "MultiNodeTerrariumService", graph_id: str, old: str, new: str
) -> str:
    """Rename the channel in every part of the team, or in none when one refuses.

    The parts have to hear each other again afterwards: their channels are noted in
    the record as unheard.
    """
    team = frozenset(record_of(service).team_of(service, graph_id))
    if len(team) == 1:
        node = await service._resolve_graph_home(graph_id)
        return await service.service_for(node).rename_channel(graph_id, old, new)
    new = new.strip()
    if new == old:
        return new
    async with changing_teams(service):
        parts = await gather_parts(service, team)
        _refuse_taken(parts, new)
        having = [part for part in parts if _has(part, old)]
        done, lost = await _rename_there(service, having, old, new, team)
        reached = {part["graph_id"] for part in parts if is_there(part)} - lost
        for away in team - reached:
            record_of(service).renamed_channels.rename(away, old, new, team)
        _follow(service, team, old, new, done)
    return new


def _has(part: dict[str, Any], name: str) -> bool:
    return any(channel["name"] == name for channel in part["channels"])


def _refuse_taken(parts: Iterable[dict[str, Any]], name: str) -> None:
    """No channel or creature of the team is called so, on any machine."""
    for part in parts:
        if _has(part, name) or any(one["name"] == name for one in part["creatures"]):
            raise ChannelRenameError("name_taken", f"Name {name!r} is already in use")


async def _rename_there(
    service: "MultiNodeTerrariumService",
    parts: list[dict[str, Any]],
    old: str,
    new: str,
    team: Collection[str],
) -> tuple[set[str], set[str]]:
    """Rename in the parts whose machine is there: the graphs that did, and those that
    gave no answer yet. One that refuses has the others take their old name again.

    A late machine is waited for only when no other one has the channel.
    """
    done: dict[str, str] = {}
    lost: dict[str, Exception] = {}
    for part in filter(is_there, parts):
        graph_id, node = part["graph_id"], part["machine"]
        try:
            worker = service.service_for(node)
            renaming = worker.rename_channel(graph_id, old, new, team=team)
            await record_of(service).late.ask(node, renaming)
        except _REFUSALS:
            for one, at in done.items():
                await _take_back(service.service_for(at), one, new, old, team)
            raise
        except Exception as exc:  # noqa: BLE001 - it is asked again once it answers
            logger.info("a channel is not renamed yet", node=node, error=str(exc))
            lost[graph_id] = exc
        else:
            done[graph_id] = node
    if not done:
        ends = await ask_each((one, in_the_end(why)) for one, why in lost.items())
        lost = {one: end for one, end in ends if isinstance(end, Exception)}
        done = dict.fromkeys(one for one, _end in ends if one not in lost)
    if not done:
        refused = (why for why in lost.values() if isinstance(why, _REFUSALS))
        missing = KeyError(f"channel {old!r} not found")
        raise next(refused, next(iter(lost.values()), missing))
    return set(done), set(lost)


async def _take_back(
    worker: Any, graph_id: str, new: str, old: str, team: Collection[str]
) -> None:
    try:
        await worker.rename_channel(graph_id, new, old, team=team)
    except Exception as exc:  # noqa: BLE001 - the others still take theirs back
        logger.warning("a channel kept its new name", graph=graph_id, error=str(exc))


def _follow(
    service: "MultiNodeTerrariumService",
    team: Collection[str],
    old: str,
    new: str,
    done: Collection[str],
) -> None:
    """Know the channel by its new name in everything the host keeps of the team."""
    record = record_of(service)

    def renamed(bridge: Bridge) -> Bridge:
        ends = {bridge.hearer[1], bridge.sender[1]}
        its = bridge.channel == old and ends & set(team)
        return replace(bridge, channel=new) if its else bridge

    for held in (service._cross_subs, record.subscriptions):
        for key, graphs in list(held.items()):
            if key[3] == old and (key[2] in team or graphs & set(team)):
                del held[key]
                held[(*key[:3], new)] = graphs
    record.unheard = {renamed(one) for one in record.unheard}
    _pass_on_again(service, done, new)
    for node, listed in record.creatures.items():
        record.creatures[node] = tuple(
            _on_new(one, old, new) if one.graph_id in team else one for one in listed
        )


def _pass_on_again(
    service: "MultiNodeTerrariumService", graphs: Collection[str], name: str
) -> None:
    """Have the channel between ``graphs`` and others subscribed to anew: what one sent
    before the other knew the name waits for that."""
    record_of(service).unheard |= {
        Bridge((hearer, graph), (sender, own), name)
        for (hearer, sender, own, channel), hear in service._cross_subs.items()
        for graph in hear
        if channel == name and {own, graph} & set(graphs)
    }


def _on_new(one: "CreatureInfo", old: str, new: str) -> "CreatureInfo":
    """What is known of a creature, with the new name of a channel it is on."""
    listen, send = (
        type(names)(new if name == old else name for name in names)
        for names in (one.listen_channels, one.send_channels)
    )
    return replace(one, listen_channels=listen, send_channels=send)


async def rename_waiting(service: "MultiNodeTerrariumService") -> bool:
    """Rename in parts that run again what their team renamed; whether any was."""
    notes = record_of(service).renamed_channels
    if not notes:
        return False
    await service.list_creatures()
    changed = False
    for note in notes.of(graph_homes(service)):
        try:
            async with service._cluster_lock():
                changed |= await _rename_late(service, note)
        except ChannelRenameError as exc:
            logger.warning(
                "a channel keeps its old name on one machine",
                graph_id=note.graph_id,
                channel=note.old,
                error=str(exc),
            )
        except Exception as exc:  # noqa: BLE001 - it is tried after the next list
            logger.warning(
                "a channel is not renamed yet",
                graph_id=note.graph_id,
                channel=note.old,
                error=str(exc),
            )
            continue
        notes.settle(note)
    return changed


async def _rename_late(
    service: "MultiNodeTerrariumService", note: RenamedChannel
) -> bool:
    """Rename a channel of one part; another one there of that name makes room."""
    graph_id, team = note.graph_id, note.team
    worker = service.service_for(graph_homes(service)[graph_id])
    names = {channel.name for channel in await worker.list_channels(graph_id)}
    if note.old not in names:
        return False
    if note.new in names:
        numbered = (f"{note.new[:60]}-{number}" for number in count(2))
        aside = next(name for name in numbered if name not in names)
        await worker.rename_channel(graph_id, note.new, aside, team=team)
        deleted = record_of(service).deleted_channels
        for one in deleted.of([graph_id]):
            if one.name == note.new:
                deleted.settle(one)
                deleted.add(replace(one, name=aside))
    await worker.rename_channel(graph_id, note.old, note.new, team=team)
    _pass_on_again(service, [graph_id], note.new)
    return True


__all__ = ["rename_channel", "rename_waiting"]
