"""Connect the team notes of a graph to the engine that runs its creatures."""

import weakref
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.memory.team.board import TeamHost, team_of

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def connect_team(env: Environment, engine: "Terrarium") -> None:
    """Tell the team notes of ``env`` who is in the graph, here and elsewhere.

    ``engine._team_link`` leads to the parts of the graph on other machines; the
    Laboratory sets it.
    """
    if env.team_notes.host is not None:
        return
    engine_ref, env_ref = weakref.ref(engine), weakref.ref(env)

    def members() -> list[Any]:
        live, own = engine_ref(), env_ref()
        if live is None or own is None:
            return []
        return [
            creature
            for creature in live._creatures.values()
            if getattr(creature.agent, "environment", None) is own
        ]

    def link() -> tuple[Any, str]:
        found = members()
        graph_id = found[0].graph_id if found else ""
        return getattr(engine_ref(), "_team_link", None), graph_id

    def linked() -> bool:
        way, graph_id = link()
        return way is not None and way.linked(graph_id)

    def changed() -> None:
        way, graph_id = link()
        if way is not None and way.linked(graph_id):
            way.changed(graph_id)

    env.team_notes.host = TeamHost(
        agents=lambda: [c.agent for c in members() if team_of(c.agent) is not None],
        linked=linked,
        changed=changed,
    )
