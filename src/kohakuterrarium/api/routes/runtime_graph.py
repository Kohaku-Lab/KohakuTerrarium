"""Serialize live runtime graphs for the graph editor.

Snapshots contain backend topology, creatures, shared channels, and output
wiring. Frontend layout remains separate UI state and is never inferred or
persisted here.
"""

import json
import time
from typing import Any

from fastapi import APIRouter, Depends

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.creature.naming import find_called, graph_members
from kohakuterrarium.terrarium.creature.ops import saved_session_name
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.terrarium.graph.topology import GraphTopology

router = APIRouter()


@router.get("/graph")
async def runtime_graph_snapshot(
    service: TerrariumService = Depends(get_service),
):
    """Return normalized live graphs from all services.

    Multi-node services merge per-node snapshots and annotate each graph with
    its node. Graph IDs are globally unique, so no additional namespacing is
    required.
    """
    return await service.runtime_graph_snapshot()


def build_runtime_graph_snapshot(engine: Terrarium) -> dict[str, Any]:
    """Build a normalized graph-editor snapshot from a live engine.

    Graphs are ordered by session creation time so auto-layout appends newer
    graphs after existing ones; ``graph_id`` provides deterministic tie
    breaking.
    """

    def _order_key(graph: GraphTopology) -> tuple[str, str]:
        """Order graphs chronologically with a stable ID tie breaker."""
        meta = lifecycle.get_session_meta(engine, graph.graph_id)
        return (meta.get("created_at", ""), graph.graph_id)

    graphs = []
    for graph in sorted(engine.list_graphs(), key=_order_key):
        graphs.append(_graph_to_dict(engine, graph))
    return {
        "version": int(time.time() * 1000),
        "graphs": graphs,
    }


def _graph_to_dict(engine: Terrarium, graph: GraphTopology) -> dict[str, Any]:
    """Serialize one graph and its runtime-owned relationships."""
    meta = lifecycle.get_session_meta(engine, graph.graph_id)
    creatures = _creatures_for_graph(engine, graph)
    channels = _channels_for_graph(engine, graph)
    return {
        "graph_id": graph.graph_id,
        "kind": meta.get("kind") or ("terrarium" if len(creatures) > 1 else "creature"),
        "name": meta.get("name") or graph.graph_id,
        "created_at": meta.get("created_at", ""),
        "config_path": meta.get("config_path", ""),
        "pwd": meta.get("pwd", ""),
        "has_root": bool(meta.get("has_root", False)),
        "session_name": saved_session_name(engine, graph.graph_id),
        "creatures": creatures,
        "channels": channels,
        "output_edges": _output_edges_for_graph(engine, graph, creatures),
        "max_creatures": graph.max_creatures,
    }


def _creatures_for_graph(
    engine: Terrarium, graph: GraphTopology
) -> list[dict[str, Any]]:
    """Serialize graph creatures and select one compatibility root.

    ``is_privileged`` is canonical and may be true for multiple creatures.
    Legacy ``is_root`` is assigned to at most one privileged creature, preferring
    ID ``root``, then name ``root``, then the first privileged creature.
    """
    creatures: list[dict[str, Any]] = []
    privileged_ids: list[str] = []
    raw_creatures: list = []
    for creature_id in graph.creature_ids:
        try:
            creature = engine.get_creature(creature_id)
        except KeyError:
            continue
        raw_creatures.append((creature_id, creature))
        if getattr(creature, "is_privileged", False) and not is_guest(creature):
            privileged_ids.append(creature_id)

    root_id = ""
    if privileged_ids:
        # Preserve the recipe root convention while keeping the fallback
        # deterministic for merged graphs with multiple privileged creatures.
        for cid in privileged_ids:
            if cid == "root":
                root_id = cid
                break
        if not root_id:
            for cid in privileged_ids:
                c = engine._creatures.get(cid)
                if c is not None and c.name == "root":
                    root_id = cid
                    break
        if not root_id:
            root_id = privileged_ids[0]

    for creature_id, creature in raw_creatures:
        status = dict(creature.get_status())
        status["is_privileged"] = bool(getattr(creature, "is_privileged", False))
        status["is_root"] = creature_id == root_id
        status["parent_creature_id"] = getattr(creature, "parent_creature_id", None)
        status["graph_id"] = graph.graph_id
        # Local snapshots originate on the host; remote services rewrite this
        # field to their worker ID when aggregating across nodes.
        status["home_node"] = "_host"
        creatures.append(status)
    return creatures


def _channels_for_graph(
    engine: Terrarium, graph: GraphTopology
) -> list[dict[str, Any]]:
    """Serialize the union of topology-declared and runtime channels."""
    env = engine._environments.get(graph.graph_id)
    registry = getattr(env, "shared_channels", None) if env is not None else None
    names = set(graph.channels)
    if registry is not None:
        names.update(registry.list_channels())

    channels: list[dict[str, Any]] = []
    for name in sorted(names):
        topo_info = graph.channels.get(name)
        runtime_channel = registry.get(name) if registry is not None else None
        channel_type = ""
        description = ""
        if topo_info is not None:
            description = getattr(topo_info, "description", "") or ""
        if runtime_channel is not None:
            channel_type = channel_type or getattr(runtime_channel, "channel_type", "")
            description = (
                description or getattr(runtime_channel, "description", "") or ""
            )
        history = list(getattr(runtime_channel, "history", []) or [])
        channels.append(
            {
                "name": name,
                "type": channel_type or "broadcast",
                "description": description,
                "direct": bool(getattr(topo_info, "direct", False)),
                "creator": getattr(topo_info, "creator", None),
                "closed": bool(getattr(topo_info, "closed", False)),
                "qsize": int(getattr(runtime_channel, "qsize", 0) or 0),
                "message_count": len(history),
                "last_message": _message_to_dict(history[-1]) if history else None,
            }
        )
    return channels


def _output_edges_for_graph(
    engine: Terrarium,
    graph: GraphTopology,
    creatures: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Serialize output wiring and resolve each edge target to a creature ID."""
    edges: list[dict[str, Any]] = []
    for creature in creatures:
        creature_id = creature.get("creature_id") or creature.get("agent_id")
        if not creature_id:
            continue
        try:
            output_edges = engine.list_output_wiring(creature_id)
        except Exception:
            output_edges = []
        for edge in output_edges:
            edge_dict = dict(edge)
            edge_id = edge_dict.get("edge_id") or edge_dict.get("id", "")
            target = edge_dict.get("to", "")
            edge_dict["edge_id"] = edge_id
            edge_dict["from"] = creature_id
            edge_dict["from_name"] = creature.get("name", "")
            edge_dict["to_creature_id"] = _resolve_target_creature_id(
                graph, creatures, target
            ) or _renamed_target_id(engine, graph, target)
            edge_dict["graph_id"] = graph.graph_id
            edges.append(edge_dict)
    return edges


def _renamed_target_id(engine: Terrarium, graph: GraphTopology, target: str) -> str:
    """The id of the creature an output target names by an earlier name."""
    owner = find_called(graph_members(engine, graph.graph_id), target)
    return owner.creature_id if owner is not None else ""


def _resolve_target_creature_id(
    graph: GraphTopology,
    creatures: list[dict[str, Any]],
    target: str,
) -> str:
    """Resolve an output target expressed as an ID, name, or legacy root alias."""
    if not target:
        return ""
    by_id = {
        c.get("creature_id") or c.get("agent_id"): c
        for c in creatures
        if c.get("creature_id") or c.get("agent_id")
    }
    if target in by_id:
        return target
    for creature in creatures:
        creature_id = creature.get("creature_id") or creature.get("agent_id") or ""
        if target == creature.get("name"):
            return creature_id
        if target == "root" and creature.get("is_root"):
            return creature_id
    if target in graph.creature_ids:
        return target
    return ""


def _message_to_dict(message: Any) -> dict[str, Any]:
    """Serialize a channel message with JSON-safe content and metadata."""
    return {
        "message_id": getattr(message, "message_id", ""),
        "sender": getattr(message, "sender", ""),
        "content": _jsonable(getattr(message, "content", "")),
        "content_preview": _preview(getattr(message, "content", "")),
        "timestamp": _timestamp_to_string(getattr(message, "timestamp", None)),
        "metadata": _jsonable(getattr(message, "metadata", {}) or {}),
        "reply_to": getattr(message, "reply_to", None),
    }


def _jsonable(value: Any) -> Any:
    """Preserve JSON-serializable values and stringify unsupported objects."""
    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)


def _preview(value: Any, limit: int = 160) -> str:
    """Render a single-line, length-bounded message preview."""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except TypeError:
            text = str(value)
    text = text.replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _timestamp_to_string(value: Any) -> str:
    """Return an ISO timestamp when supported, otherwise a string value."""
    if value is None:
        return ""
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        return isoformat()
    return str(value)
