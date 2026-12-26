"""Whole sessions that stop or end once the machine that runs them is back."""

from collections.abc import Collection
from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.multi_node.away.removed_creatures import RemovedCreature
from kohakuterrarium.terrarium.multi_node.record import record_of

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

STOP = "stop_session"
END = "end_session"


def absent_sessions(
    service: "MultiNodeTerrariumService", graph_ids: Collection[str]
) -> dict[str, str]:
    """Those of these graphs whose machine is away, each with that machine.

    One whose creatures are all to be removed is none of them.
    """
    record = record_of(service)
    return {
        one.graph_id: node
        for node in record.left
        for one in record.creatures.get(node, ())
        if one.graph_id in graph_ids and record.holder(one.graph_id) == node
    }


def stop_later(
    service: "MultiNodeTerrariumService", graph_id: str, node: str, *, end: bool
) -> None:
    """Have ``node`` stop a session once it is back, and ``end`` its conversation.

    The note is one for each creature, so that it follows them into whatever graph
    the machine has them in by then.
    """
    record = record_of(service)
    for one in record.creatures.get(node, ()):
        if one.graph_id != graph_id:
            continue
        note = RemovedCreature(
            creature_id=one.creature_id,
            former_ids=frozenset(one.former_ids),
            name=one.name,
            machine=node,
            process=record.processes.get(node, ""),
            graph_id=graph_id,
            by_user=True,
            action=END if end else STOP,
        )
        record.removed_creatures.add(note)


def keep_running(service: "MultiNodeTerrariumService", graph_id: str) -> bool:
    """Take back :func:`stop_later` for a session and its team; whether it was noted."""
    record = record_of(service)
    return record.removed_creatures.withdraw_sessions(record.team_of(service, graph_id))


async def called_off(service: "MultiNodeTerrariumService", graph_id: str) -> bool:
    """Have a session and its team go on that were to stop; whether they were.

    A stop that their machine is just carrying out ends first.
    """
    record = record_of(service)
    team = record.team_of(service, graph_id)
    return await record.removed_creatures.call_off_sessions(team)


__all__ = [
    "END",
    "STOP",
    "absent_sessions",
    "called_off",
    "keep_running",
    "stop_later",
]
