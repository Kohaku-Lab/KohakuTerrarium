"""Do on a machine that is back what its team did while it was away."""

from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.multi_node.channel_edits import drop_deleted_channels
from kohakuterrarium.terrarium.multi_node.record import (
    HostRecord,
    is_being_resumed,
    record_of,
)
from kohakuterrarium.terrarium.multi_node.removed_creatures import RemovedCreature
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


def is_due(service: "MultiNodeTerrariumService") -> bool:
    """Whether a part that answers now has something left to do."""
    record = record_of(service)
    left = (
        record.removed_creatures,
        record.deleted_channels,
        record.unheard,
        record.unended,
    )
    if not any(left):
        return False
    answering = set(service._remotes) - set(service._unanswered)
    graphs = {
        graph
        for graph, node in graph_homes(service).items()
        if node in answering and not is_being_resumed(service, graph)
    }
    if record.deleted_channels.of(graphs):
        return True
    if any(answering.issuperset(key[:2]) for key in record.unended):
        return True
    if any(graphs.issuperset(g for _node, g in one.link) for one in record.unheard):
        return True
    return any(
        note.graph_id in graphs or note.machine in answering & record.listed
        for note in record.removed_creatures.everything()
        if not is_being_resumed(service, note.graph_id)
        and (_find(service, note) or _is_over(service, note))
    )


async def carry_out(service: "MultiNodeTerrariumService") -> bool:
    """Delete channels and remove creatures as noted; whether anything changed."""
    changed = await drop_deleted_channels(service)
    notes = record_of(service).removed_creatures
    if not notes:
        return changed
    async with notes.lock:
        await service.list_creatures()
        due = {
            note: found
            for note in notes.everything()
            if (found := _find(service, note)) or _is_over(service, note)
        }
        notes.under_way = {note.key for note in due}
        try:
            for note, creature_id in due.items():
                changed |= await _carry_out(service, note, creature_id)
        finally:
            notes.under_way = set()
    return changed


async def _carry_out(
    service: "MultiNodeTerrariumService", note: RemovedCreature, creature_id: str
) -> bool:
    try:
        done = bool(creature_id) and await _remove(service, note, creature_id)
    except Exception as exc:  # noqa: BLE001 - it is tried after the next list
        logger.warning(
            "a removed creature is still there",
            creature_id=note.creature_id,
            machine=note.machine,
            error=str(exc),
        )
        return False
    record_of(service).removed_creatures.settle(note)
    return done


async def _remove(
    service: "MultiNodeTerrariumService", note: RemovedCreature, creature_id: str
) -> bool:
    info = await service.get_creature_info(creature_id)
    # Somebody made it privileged since: only the user removes such a one.
    if info is None or info.is_privileged and not note.by_user:
        return False
    below = _below(service, creature_id) if note.subtree else []
    going, subtree = [creature_id], note.subtree
    if not note.by_user and any(one.is_privileged for one in below):
        going = [one.creature_id for one in below if not one.is_privileged]
        going, subtree = [*going, creature_id], False
    try:
        for one in going:
            await service.remove_creature(one, subtree=subtree)
    except KeyError:
        return False
    return True


def _below(
    service: "MultiNodeTerrariumService", creature_id: str
) -> list["CreatureInfo"]:
    """Everything below a creature as listed last, the farthest first."""
    listed = [one for on in _answered(service).values() for one in on]
    found, nearest = [], {creature_id}
    while nearest:
        level = [one for one in listed if one.parent_creature_id in nearest]
        level = [one for one in level if one not in found]
        found += level
        nearest = {one.creature_id for one in level}
    return found[::-1]


def _find(service: "MultiNodeTerrariumService", note: RemovedCreature) -> str:
    """The id that the creature of a note runs by now, empty while it does not."""
    listed = _answered(service)
    return next(
        (
            one.creature_id
            for node, creatures in listed.items()
            for one in creatures
            if note.is_it(one, node) and service.home_of(one.creature_id) == node
        ),
        "",
    )


def _is_over(service: "MultiNodeTerrariumService", note: RemovedCreature) -> bool:
    """Whether its graph, or the process that ran it, goes on without the creature."""
    record, listed = record_of(service), _answered(service)
    if any(one.graph_id == note.graph_id for on in listed.values() for one in on):
        return True
    same = bool(note.process) and record.processes.get(note.machine) == note.process
    return same and note.machine in listed


def _answered(service: "MultiNodeTerrariumService") -> dict[str, tuple]:
    """The creatures of each machine that answered when it was asked last."""
    record: HostRecord = record_of(service)
    return {
        node: record.creatures.get(node, ())
        for node in service._remotes
        if node in record.listed and node not in service._unanswered
    }


__all__ = ["carry_out", "is_due"]
