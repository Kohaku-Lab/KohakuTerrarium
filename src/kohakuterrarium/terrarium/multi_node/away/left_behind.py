"""Do on a machine that is back what its team did while it was away."""

from typing import TYPE_CHECKING

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.terrarium.multi_node.away.removed_creatures import RemovedCreature
from kohakuterrarium.terrarium.multi_node.away.stopped_sessions import END
from kohakuterrarium.terrarium.multi_node.channel_rename import rename_waiting
from kohakuterrarium.terrarium.multi_node.channels.edits import drop_deleted_channels
from kohakuterrarium.terrarium.multi_node.group.limits import give_waiting_limits
from kohakuterrarium.terrarium.multi_node.group.node import CHANGE
from kohakuterrarium.terrarium.multi_node.record import (
    HostRecord,
    is_being_resumed,
    part_removed,
    record_of,
)
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.tools.changes import ChangeRefused
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

HOLD_SECONDS = 30.0


def is_due(service: "MultiNodeTerrariumService") -> bool:
    """Whether a part that answers now has something left to do."""
    record = record_of(service)
    left = (
        *record.notes,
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
    of_graphs = (record.renamed_channels, record.deleted_channels, record.line_limits)
    if any(notes.of(graphs) for notes in of_graphs):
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
    """Do to channels and creatures what is noted; whether a team changed by it."""
    await give_waiting_limits(service)
    changed = await rename_waiting(service)
    changed |= await drop_deleted_channels(service)
    notes = record_of(service).removed_creatures
    if not notes:
        return changed
    async with notes.lock:
        # What was known of them last lacks the creatures to remove.
        there = {note.machine for note in notes.everything()} & set(service._remotes)
        await service.list_creatures(nodes=there)
        due = {
            note: found
            # What is removed must be gone from a session before it stops.
            for note in sorted(notes.everything(), key=lambda n: n.is_session_stop)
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
    notes = record_of(service).removed_creatures
    try:
        if not notes.has(note):
            return False
        if note.is_session_stop:
            done = await _stop_session(service, note, creature_id)
        else:
            carry = _hold if note.is_hold else _remove
            done = bool(creature_id) and await carry(service, note, creature_id)
    except Exception as exc:  # noqa: BLE001 - it is tried after the next list
        logger.warning(
            "what was noted for a creature is not done yet",
            creature_id=note.creature_id,
            action=note.action,
            machine=note.machine,
            error=str(exc),
        )
        return False
    notes.settle(note)
    return done


async def _hold(
    service: "MultiNodeTerrariumService", note: RemovedCreature, creature_id: str
) -> bool:
    """Stop, pause or kill a creature that still runs, unless it was told else since.

    The stop of a whole session stops it alone.
    """
    notes = record_of(service).removed_creatures
    info = await service.get_creature_info(creature_id)
    if info is None or info.is_privileged and not note.by_user:
        return False
    if not notes.has(note):
        return False
    node = service.home_of(creature_id)
    action = "stop" if note.is_session_stop else note.action
    args = {"creature_id": creature_id, "action": action}
    body = {"change": "control", "args": args}
    call = service.node_call(CHANGE, body, node=node, timeout=HOLD_SECONDS)
    try:
        async with notes.telling(note):
            await while_heard(service._host, node, call)
    except (ChangeRefused, KeyError, NodeOperationError) as exc:
        logger.info("a creature is left as it is", reason=str(exc))
        return False
    return True


async def _stop_session(
    service: "MultiNodeTerrariumService", note: RemovedCreature, creature_id: str
) -> bool:
    """Stop the session a creature is in now, or mark one that ended with its machine.

    Where the machine joined it with a session that nobody stopped, the creature alone
    stops.
    """
    if _is_outdated(service, note):
        return False
    record, listed = record_of(service), _answered(service).get(note.machine, ())
    found = next((one for one in listed if one.creature_id == creature_id), None)
    if creature_id and found is None:
        return False  # it stopped with the session, for the note of another creature
    graph_id = found.graph_id if found is not None else note.graph_id
    notes = [n for n in record.removed_creatures.everything() if n.is_session_stop]
    stopped = {
        one.creature_id for one in listed for n in notes if n.is_it(one, note.machine)
    }
    below = {one.creature_id for top in stopped for one in _below(service, top)}
    members = {one.creature_id for one in listed if one.graph_id == graph_id}
    if found is not None and members - stopped - below:
        return await _hold(service, note, creature_id)
    await service.group.stop_session(graph_id, note.machine, note.action == END)
    await service.list_creatures(nodes={note.machine})
    return True


async def _remove(
    service: "MultiNodeTerrariumService", note: RemovedCreature, creature_id: str
) -> bool:
    info = await service.get_creature_info(creature_id)
    # Somebody made it privileged since: only the user removes such a one.
    if info is None:
        return False
    if info.is_privileged and not note.by_user:
        part_removed(service, info.graph_id, is_so=False)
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
    if _is_outdated(service, note):
        return ""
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
    if _is_outdated(service, note):
        return True
    record, listed = record_of(service), _answered(service)
    if any(one.graph_id == note.graph_id for on in listed.values() for one in on):
        return True
    if note.is_session_stop:
        return note.machine in listed
    same = bool(note.process) and record.processes.get(note.machine) == note.process
    return same and note.machine in listed


def _is_outdated(service: "MultiNodeTerrariumService", note: RemovedCreature) -> bool:
    """Whether the run that a hold was meant for has ended.

    A session that is resumed runs all its creatures again.
    """
    record = record_of(service)
    if not note.is_hold:
        return False
    if record.is_elsewhere(note.graph_id, note.machine):
        return True
    now = record.processes.get(note.machine) if note.machine in record.listed else None
    if not now or not note.process or now == note.process:
        return False
    # One that ended with the process is still to be marked, or may come back.
    listed = _answered(service).get(note.machine, ())
    return any(note.is_it(one, note.machine) for one in listed)


def _answered(service: "MultiNodeTerrariumService") -> dict[str, tuple]:
    """The creatures of each machine that answered when it was asked last."""
    record: HostRecord = record_of(service)
    return {
        node: record.creatures.get(node, ())
        for node in service._remotes
        if node in record.listed and node not in service._unanswered
    }


__all__ = ["carry_out", "is_due"]
