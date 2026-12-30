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
from kohakuterrarium.terrarium.session.joined_name import NAME_KEYS
from kohakuterrarium.terrarium.session.own_order import ORDER_KEY

# What the lists show of a session's metadata, and what a host keeps of one.
_META = (
    "conversation_id",
    "remote_session_path",
    "config_type",
    "pwd",
    "last_active",
    *NAME_KEYS,
    "agents",
    "summary",
    "terrarium_name",
    "config_path",
    "created_at",
    "started_by",
    ORDER_KEY,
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


def _comes_back(engine: Any, graph_id: str) -> bool:
    """Whether a session that has no open store yet is still being resumed."""
    if graph_id in getattr(engine, "_restoring_stores", {}):
        return True
    return not any(member.is_running for member in graph_members(engine, graph_id))


def _fact(engine: Any, graph_id: str, store: Any, comes_back: bool) -> dict[str, Any]:
    fact: dict[str, Any] = {"path": None, "key": None, "meta": {}, "move": None}
    fact |= {"kept_path": None, "comes_back": comes_back, "unread": False}
    if store is not None:
        fact["path"] = str(store.path)
        fact["key"] = _key_of(store)
        fact["kept_path"] = store.kept_path
        unread: list[Any] = []
        try:
            known = dict(
                read_values(store.meta, _META, what="meta key", unreadable=unread)
            )
            fact["meta"] = {key: known.get(key) for key in _META}
            fact["unread"] = bool(unread)
        except Exception:  # noqa: BLE001 - the row is shown without its metadata
            fact["unread"] = True
    move = _move.live_move_state(engine, graph_id)
    if move is not None:
        fact["move"] = {"pwd": move.pwd, "pending": move.pending, "error": move.error}
    return fact


def _facts(engine: Any, found: dict[str, tuple]) -> dict[str, dict[str, Any]]:
    return {graph_id: _fact(engine, graph_id, *one) for graph_id, one in found.items()}


@node_op("sessions.bridges")
async def bridges(service: Any) -> list[dict[str, Any]]:
    """The channels between sessions here and sessions on other nodes."""
    adapter = getattr(service.engine, "_broadcast_adapter", None)
    return adapter.bridges() if adapter is not None else []


@node_op("sessions.live_facts")
async def live_facts(service: Any) -> dict[str, dict[str, Any]]:
    """Per graph: the session file, its metadata and a workspace move under way.

    ``comes_back`` says that a session without a file is still being resumed,
    ``unread`` that some of its metadata could not be read now.
    """
    engine = service.engine
    stores = _open_stores(engine)
    # What belongs together is read in one go; the thread only reads the metadata.
    found = {
        graph_id: (
            store := stores.get(graph_id),
            store is None and _comes_back(engine, graph_id),
        )
        for graph_id in [graph.graph_id for graph in engine.list_graphs()]
    }
    return await asyncio.to_thread(_facts, engine, found)
