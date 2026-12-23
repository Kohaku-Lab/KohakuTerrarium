"""What the lists of open sessions show of the sessions running on a node."""

import asyncio
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.vault.io import read_values
from kohakuterrarium.studio.persistence import workspace_move as _move
from kohakuterrarium.studio.sessions.registry import stores_for
from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.service.node.registry import node_op

# What the lists show of a session's metadata, and what a host keeps of one.
_META = (
    "conversation_id",
    "remote_session_path",
    "config_type",
    "pwd",
    "last_active",
    "name",
    "terrarium_name",
    "config_path",
    "created_at",
    "started_by",
)

_keys: WeakKeyDictionary[Any, str] = WeakKeyDictionary()


def _open_stores(engine: Any) -> dict[str, Any]:
    """The open store of every running session; Studio's own registry goes first."""
    return {
        graph_id: store
        for known in (getattr(engine, "_session_stores", {}), stores_for(engine))
        for graph_id, store in list(known.items())
        if store is not None and not getattr(store, "_closed", False)
    }


def _key_of(store: Any) -> str:
    """The ``session_key`` of the file ``store`` holds open; it stays the same while it does."""
    key = _keys.get(store)
    if key is None:
        key = _keys[store] = session_key(store.path)
    return key


def _fact(engine: Any, graph_id: str, store: Any) -> dict[str, Any]:
    fact: dict[str, Any] = {"path": None, "key": None, "meta": {}, "move": None}
    if store is None:
        members = graph_members(engine, graph_id)
        fact["comes_back"] = not any(creature.is_running for creature in members)
    else:
        fact["path"] = str(store.path)
        fact["key"] = _key_of(store)
        try:
            known = dict(read_values(store.meta, _META, what="meta key"))
            fact["meta"] = {key: known.get(key) for key in _META}
        except Exception:  # noqa: BLE001 - the row is shown without its metadata
            fact["meta"] = {}
    move = _move.live_move_state(engine, graph_id)
    if move is not None:
        fact["move"] = {"pwd": move.pwd, "pending": move.pending, "error": move.error}
    return fact


def _facts(engine: Any, graph_ids: list[str]) -> dict[str, dict[str, Any]]:
    stores = _open_stores(engine)
    return {
        graph_id: _fact(engine, graph_id, stores.get(graph_id))
        for graph_id in graph_ids
    }


@node_op("sessions.bridges")
async def bridges(service: Any) -> list[dict[str, Any]]:
    """The channels between sessions here and sessions on other nodes."""
    adapter = getattr(service.engine, "_broadcast_adapter", None)
    return adapter.bridges() if adapter is not None else []


@node_op("sessions.live_facts")
async def live_facts(service: Any) -> dict[str, dict[str, Any]]:
    """Per graph: the session file, its metadata and a workspace move under way.

    ``comes_back`` says that a session without a file is still being resumed.
    """
    engine = service.engine
    graph_ids = [graph.graph_id for graph in engine.list_graphs()]
    return await asyncio.to_thread(_facts, engine, graph_ids)
