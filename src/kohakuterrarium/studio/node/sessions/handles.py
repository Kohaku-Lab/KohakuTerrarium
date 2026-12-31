"""List and describe the sessions of a node's own engine."""

from typing import Any

from kohakuterrarium.studio.sessions.handles import (
    Session,
    SessionListing,
    channel_row,
)
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.own_order import Order, order_in, saved_order
from kohakuterrarium.terrarium.session.shown_name import shown_name


def has_session(engine: Terrarium, session_id: str) -> bool:
    return any(graph.graph_id == session_id for graph in engine.list_graphs())


def is_coming(engine: Terrarium, session_id: str) -> bool:
    """Whether a session is still being resumed: creatures of it may be missing."""
    if session_id in engine._session_stores:
        return False
    try:
        is_empty = not _graph(engine, session_id).creature_ids
    except KeyError:
        return False
    return is_empty or session_id in engine._restoring_stores


def _graph(engine: Terrarium, session_id: str) -> Any:
    for graph in engine.list_graphs():
        if graph.graph_id == session_id:
            return graph
    raise KeyError(f"session {session_id!r} not found")


def session_listings(engine: Terrarium) -> list[SessionListing]:
    """One listing per graph."""
    metas = meta_for(engine)
    listings = []
    for graph in engine.list_graphs():
        meta = metas.get(graph.graph_id, {})
        listings.append(
            SessionListing(
                session_id=graph.graph_id,
                name=shown_name(engine, graph.graph_id, meta.get("name", "")),
                running=True,
                creatures=len(graph.creature_ids),
                node_id=meta.get("on_node", "_host"),
            )
        )
    return listings


def _channels(engine: Terrarium, graph: Any) -> list[dict[str, Any]]:
    """The channels of a graph, also those that nobody but its creatures knows."""
    env = engine._environments.get(graph.graph_id)
    live = env.shared_channels.get_channel_info() if env is not None else []
    return [
        channel_row(known) if (known := graph.channels.get(info["name"])) else info
        for info in live
    ]


def session_handle(engine: Terrarium, session_id: str) -> Session:
    """The :class:`Session` of a live graph; ``KeyError`` when there is none."""
    graph = _graph(engine, session_id)
    meta = meta_for(engine).get(session_id, {})
    home_node = meta.get("on_node", "_host") or "_host"
    creatures = session_creatures(engine, session_id, graph=graph)
    for status in creatures:
        # Every creature in a graph shares the graph's home site.
        status["home_node"] = home_node
    return Session(
        session_id=session_id,
        name=shown_name(engine, session_id, meta.get("name", "")),
        creatures=creatures,
        channels=_channels(engine, graph),
        created_at=meta.get("created_at", ""),
        config_path=meta.get("config_path", ""),
        pwd=meta.get("pwd", ""),
        has_root=meta.get("has_root", False),
        home_node=home_node,
    )


def order_kept(engine: Terrarium, session_id: str) -> Order:
    """The order the user gave the lists of a session, as it was written."""
    if session_id in engine._session_stores:
        return saved_order(engine, session_id)
    return order_in(meta_for(engine).get(session_id) or {})


def session_creatures(
    engine: Terrarium, session_id: str, *, node_id: str = "_host", graph: Any = None
) -> list[dict[str, Any]]:
    """The status of every creature in a session, each with its ``home_node``."""
    found = []
    for creature_id in (graph or _graph(engine, session_id)).creature_ids:
        try:
            status = engine.get_creature(creature_id).get_status()
        except KeyError:
            continue
        status["home_node"] = node_id
        found.append(status)
    return found


@node_op("sessions.list")
async def list_sessions(service: Any) -> list[dict[str, Any]]:
    return [listing.to_dict() for listing in session_listings(service.engine)]


@node_op("sessions.get")
async def get_session(service: Any, *, session_id: str) -> dict[str, Any]:
    return session_handle(service.engine, session_id).to_dict()
