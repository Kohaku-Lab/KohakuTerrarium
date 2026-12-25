"""Which creatures run on every node, and under what names.

Workers count with what they reported last, this computer with what it runs now.
"""

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

# A creature as (graph, node, creature id).
Place = tuple[str, str, str]


class NodeNames:
    """Finds creatures by id, name or config name, for lookups that cannot wait."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service

    def get(self, name: str) -> set[Place]:
        """The creatures called ``name``."""
        service = self._service
        reported = service._creature_name_cache.get(name, ())
        found = {place for place in reported if place[1] != service.node_id}
        return found | {
            _place(service, creature)
            for creature in _here(service)
            if name in (creature.creature_id, creature.name, creature.config_name)
        }


def places(service: Any) -> Iterator[Place]:
    """Every creature of the connected nodes; one may come more than once.

    A thread may ask while the nodes report, so each part is copied before it is read.
    """
    here = getattr(service, "node_id", None) if _runs_creatures(service) else None
    cache = getattr(service, "_creature_name_cache", None) or {}
    for entries in list(cache.values()):
        for place in tuple(entries):
            if place[1] != here:
                yield place
    for creature in _here(service):
        yield _place(service, creature)


def graph_homes(service: object) -> dict[str, str]:
    """The connected node that holds each graph, as the nodes reported last."""
    remotes = getattr(service, "_remotes", {})
    return {
        graph: node for graph, node, _creature in places(service) if node in remotes
    }


def is_here(service: Any, *, creature_id: str = "", graph_id: str = "") -> bool:
    """Whether this computer runs the creature or the graph."""
    if (directory := getattr(service, "directory", None)) is not None:
        if creature_id:
            return directory.creature(creature_id) is not None
        return graph_id in directory.graphs
    local = getattr(service, "local", None)
    if local is None:
        return False
    if creature_id:
        return creature_id in local.engine
    return any(graph.graph_id == graph_id for graph in local.engine.list_graphs())


def _runs_creatures(service: Any) -> bool:
    return any(
        getattr(service, name, None) is not None for name in ("local", "directory")
    )


def _here(service: Any) -> list[Any]:
    """The live creatures of this computer, or what its node process said of them."""
    if (directory := getattr(service, "directory", None)) is not None:
        return directory.creatures()
    local = getattr(service, "local", None)
    return [] if local is None else local.engine.list_creatures()


def _place(service: Any, creature: Any) -> Place:
    return (creature.graph_id, service.node_id, creature.creature_id)


__all__ = ["NodeNames", "Place", "graph_homes", "is_here", "places"]
