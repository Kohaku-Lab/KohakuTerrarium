"""Which saved session a graph's history is read from."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kohakuterrarium.session.store import SessionStore
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def readable_store(engine: "Terrarium", graph_id: str) -> "SessionStore | None":
    """The session whose history a graph shows, also while it is being restored."""
    store = engine._session_stores.get(graph_id)
    if store is None:
        store = getattr(engine, "_restoring_stores", {}).get(graph_id)
    return store


__all__ = ["readable_store"]
