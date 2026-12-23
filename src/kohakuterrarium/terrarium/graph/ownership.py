"""Who spawned whom in a graph, and which channels are whose.

Pure reads of a :class:`GraphTopology`; what a creature may do with the answers
is decided in :mod:`kohakuterrarium.terrarium.tools.permission`.
"""

from kohakuterrarium.terrarium.graph.topology import GraphTopology


def children_of(graph: GraphTopology, creature_id: str) -> list[str]:
    """The creatures ``creature_id`` spawned or took over, in graph order."""
    links = graph.parent_links
    return [cid for cid in graph.creature_ids if links.get(cid) == creature_id]


def descendants(graph: GraphTopology, creature_id: str) -> list[str]:
    """Every creature below ``creature_id``, each after its own parent."""
    below: dict[str, list[str]] = {}
    for cid in graph.creature_ids:
        parent = graph.parent_links.get(cid)
        if parent is not None:
            below.setdefault(parent, []).append(cid)
    found: list[str] = []
    seen = {creature_id}
    frontier = [creature_id]
    while frontier:
        nearest = [c for p in frontier for c in below.get(p, ()) if c not in seen]
        seen.update(nearest)
        found += nearest
        frontier = nearest
    return found


def ancestors(graph: GraphTopology, creature_id: str) -> list[str]:
    """The creatures above ``creature_id``, its own creator first."""
    found: list[str] = []
    current = graph.parent_links.get(creature_id)
    while current is not None and current not in found and current != creature_id:
        found.append(current)
        current = graph.parent_links.get(current)
    return found


def channel_users(graph: GraphTopology, channel: str) -> set[str]:
    """Every creature that listens to or sends on ``channel``."""
    edges = (graph.listen_edges, graph.send_edges)
    return {cid for edge in edges for cid, names in edge.items() if channel in names}
