"""What the user always allows in a session, for a team on several machines."""


from kohakuterrarium.builtins.plugins.permgate import remembered
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


def _session(service: LocalTerrariumService, graph_id: str) -> PluginContext | None:
    """The session of a graph, through one of its creatures that run here."""
    engine = service.engine
    for creature_id in sorted(engine.get_graph(graph_id).resident_ids):
        return remembered.context_of(engine.get_creature(creature_id).agent)
    return None


@node_op("approvals.team_read")
async def team_read(
    service: LocalTerrariumService, *, graph_id: str
) -> remembered.Decisions:
    """What the user decided about tools in the part of a graph that runs here."""
    session = _session(service, graph_id)
    return {} if session is None else remembered.decisions(session)


@node_op("approvals.team_join")
async def team_join(
    service: LocalTerrariumService, *, graph_id: str, parts: list[remembered.Decisions]
) -> bool:
    """Take in what the user decided in the other parts of a graph."""
    session = _session(service, graph_id)
    return session is not None and remembered.join(session, parts)


__all__ = ["team_join", "team_read"]
