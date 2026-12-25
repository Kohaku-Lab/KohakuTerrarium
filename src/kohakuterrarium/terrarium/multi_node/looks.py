"""The looks of creatures on several machines, so that a team has none twice."""

from typing import TYPE_CHECKING

from kohakuterrarium.looks import pick
from kohakuterrarium.terrarium.multi_node.record import record_of

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )


def looks_beyond(
    service: "MultiNodeTerrariumService", graph_id: str
) -> tuple[list[str], list[str]]:
    """The looks on the workers and those of creatures that are being started.

    First those in the team of ``graph_id``, then the others.
    """
    record = record_of(service)
    team = record.team_of(service, graph_id)
    worn = [(o.graph_id, o.look) for on in record.creatures.values() for o in on]
    near: list[str] = []
    elsewhere: list[str] = []
    for graph, look in [*worn, *service.group.spawns.looks_held()]:
        (near if graph in team else elsewhere).append(look)
    return near, elsewhere


def look_for(service: "MultiNodeTerrariumService", graph_id: str) -> str:
    """A look for a creature that joins the team of ``graph_id`` from any machine."""
    near, elsewhere = looks_beyond(service, graph_id)
    team = record_of(service).team_of(service, graph_id)
    here, taken = [], ()
    if service.local is not None:
        here = service.local.engine.list_creatures()
        taken = service.local.engine.looks_taken()
    elif service.directory is not None:
        here = service.directory.creatures()
    for one in here:
        (near if one.graph_id in team else elsewhere).append(one.look)
    return pick(near, taken, elsewhere)


__all__ = ["look_for", "looks_beyond"]
