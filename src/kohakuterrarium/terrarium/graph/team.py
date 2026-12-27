"""Connect what a graph shares, its notes and MCP servers, to the engine of its creatures."""

import weakref
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.session_servers import ServersHost, SessionServers
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.memory.team.board import TeamHost, team_of

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def share_servers(engine: "Terrarium", creature: Any) -> None:
    """Have a creature that joins its graph and those that are there share their servers."""
    agent, find = creature.agent, engine.project_servers
    if not hasattr(agent, "take_session_servers"):
        return
    if find is not None:
        agent.read_project_servers = lambda: find(agent)
    ours, brought = agent.environment.mcp_servers, SessionServers()
    brought.join(agent.config.mcp_servers or ())
    brought.host = ServersHost(agents=lambda: [agent], changed=lambda: None)
    brought.join(ours.rows())
    ours.join(brought.rows())


def connect_team(env: Environment, engine: "Terrarium") -> None:
    """Tell what ``env`` holds for the team who is in the graph, here and elsewhere.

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
    env.mcp_servers.host = ServersHost(
        agents=lambda: [
            c.agent for c in members() if hasattr(c.agent, "take_session_servers")
        ],
        changed=changed,
    )
