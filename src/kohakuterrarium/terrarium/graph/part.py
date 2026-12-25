"""The part of a graph that one machine runs, as plain data, and several parts joined."""

import time
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.attention import newer_block
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.terrarium.spawn.answer import (
    is_expected,
    is_working,
    may_go_on,
)
from kohakuterrarium.terrarium.spawn.budget import Place, spawn_limit
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moment import moment

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium
    from kohakuterrarium.terrarium.service.dto import CreatureInfo

logger = get_logger(__name__)


def graph_part(engine: "Terrarium", graph: GraphTopology) -> dict[str, Any]:
    """The creatures, channels and output wires of ``graph`` in this process."""
    creatures = [
        _member(engine._creatures[cid]) | {"member_group": graph.member_groups.get(cid)}
        for cid in graph.creature_ids
        if cid in engine._creatures
    ]
    channels = [
        {
            "name": name,
            "description": info.description,
            "creator": info.creator,
            "closed": info.closed,
            "attention": info.attention,
            "last_message_ago": _last_message_ago(engine, graph.graph_id, name),
            "listeners": sorted(
                c for c, on in graph.listen_edges.items() if name in on
            ),
            "senders": sorted(c for c, on in graph.send_edges.items() if name in on),
        }
        for name, info in sorted(graph.channels.items())
    ]
    return {
        "graph_id": graph.graph_id,
        "creatures": creatures,
        "channels": channels,
        "output_edges": [
            {**edge, "from": cid}
            for cid in graph.creature_ids
            for edge in _output_wires(engine, cid)
        ],
        "max_creatures": graph.max_creatures,
    }


def _last_message_ago(engine: "Terrarium", graph_id: str, channel: str) -> float | None:
    """Seconds since the last message on a channel; None without one since the start."""
    registry = getattr(engine._environments.get(graph_id), "shared_channels", None)
    history = getattr(registry and registry.get(channel), "history", None)
    return time.time() - history[-1].timestamp.timestamp() if history else None


def _output_wires(engine: "Terrarium", creature_id: str) -> list[dict[str, Any]]:
    try:
        return engine.list_output_wiring(creature_id)
    except Exception as exc:  # noqa: BLE001 - a creature on its way out has none
        logger.debug("no output wires", creature_id=creature_id, error=str(exc))
        return []


def _member(creature: Any) -> dict[str, Any]:
    config = getattr(creature, "config", None)
    return {
        "creature_id": creature.creature_id,
        "name": creature.name,
        "status": creature.status,
        "idle_for": _idle_for(creature),
        "works": is_working(creature),
        "may_go_on": may_go_on(creature),
        "owes_answer": is_expected(creature),
        "gave_word": creature.duty.word,
        "paused": getattr(creature, "paused", False),
        "killed": getattr(creature, "killed", False),
        "is_privileged": creature.is_privileged,
        "parent_id": creature.parent_creature_id,
        "spawn_limit": spawn_limit(creature),
        "place": Place.of(creature).to_dict(),
        "graph_id": creature.graph_id,
        "listen_channels": list(creature.listen_channels),
        "send_channels": list(creature.send_channels),
        "config_name": str(getattr(config, "name", "") or ""),
        "former_names": list(getattr(creature, "former_names", None) or ()),
        "former_ids": list(getattr(creature, "former_ids", None) or ()),
        "is_guest": is_guest(creature),
    }


def _idle_for(creature: Any) -> float | None:
    """Seconds since the last turn of an idle creature ended."""
    since = moment(getattr(creature, "idle_since", None))
    return None if since is None else time.time() - since


def part_from_infos(graph_id: str, infos: "Iterable[CreatureInfo]") -> dict[str, Any]:
    """A part as far as the last list of creatures of its machine tells it."""
    creatures = [
        {
            "creature_id": info.creature_id,
            "name": info.name,
            "status": "unknown",
            "is_privileged": info.is_privileged,
            "parent_id": info.parent_creature_id,
            "place": info.place,
            "graph_id": info.graph_id,
            "listen_channels": list(info.listen_channels),
            "send_channels": list(info.send_channels),
            "config_name": info.config_name,
            "former_names": list(info.former_names),
            "former_ids": list(info.former_ids),
            "is_guest": info.guest is not None,
        }
        for info in infos
    ]
    channels: dict[str, dict[str, Any]] = {}
    for role in ("listen", "send"):
        for creature in creatures:
            for name in creature[f"{role}_channels"]:
                empty = {"name": name, "listeners": [], "senders": []}
                channel = channels.setdefault(name, empty)
                channel[f"{role}ers"].append(creature["creature_id"])
    return {
        "graph_id": graph_id,
        "creatures": creatures,
        "channels": list(channels.values()),
        "output_edges": [],
    }


def join_parts(parts: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """One list each of creatures, channels and output wires; channels meet by name."""
    creatures: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    channels: dict[str, dict[str, Any]] = {}
    for part in parts:
        creatures += part["creatures"]
        edges += part["output_edges"]
        for channel in part["channels"]:
            known = channels.setdefault(channel["name"], {})
            for key, value in channel.items():
                if key in ("listeners", "senders"):
                    known[key] = sorted({*known.get(key, ()), *value})
                elif key == "last_message_ago":
                    told = [ago for ago in (known.get(key), value) if ago is not None]
                    known[key] = min(told, default=None)
                elif key == "attention":
                    known[key] = newer_block(known.get(key), value)
                else:
                    known[key] = known.get(key) or value
    return {
        "creatures": creatures,
        "channels": [channels[name] for name in sorted(channels)],
        "output_edges": edges,
    }


__all__ = ["graph_part", "join_parts", "part_from_infos"]
