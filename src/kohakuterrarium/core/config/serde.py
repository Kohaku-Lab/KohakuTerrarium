"""AgentConfig <-> primitive-dict (de)serialization.

Keeping these helpers dependent only on configuration data types avoids
an import cycle between session resume and the terrarium engine. The wire
module re-exports them for compatibility with its existing DTO surface.
"""

from copy import deepcopy
from dataclasses import fields, is_dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.history import move_former_embedding
from kohakuterrarium.core.config.mcp_servers import load_global_mcp_servers
from kohakuterrarium.core.config.merge import (
    _merge_identity_list as merge_identity_list,
)
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    OutputConfigItem,
    SpawnConfig,
    SubAgentConfigItem,
    ToolConfigItem,
    TriggerConfig,
)
from kohakuterrarium.core.output_wiring import OutputWiringEntry

_NESTED_LIST_FIELDS: dict[str, type] = {
    "triggers": TriggerConfig,
    "tools": ToolConfigItem,
    "output_wiring": OutputWiringEntry,
}


def stringify_paths(value: Any) -> Any:
    """Recursively convert Path / tuple values to wire-safe primitives."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {k: stringify_paths(v) for k, v in value.items()}
    if isinstance(value, list):
        return [stringify_paths(v) for v in value]
    if isinstance(value, tuple):
        return [stringify_paths(v) for v in value]
    return value


_PLAIN = frozenset({str, int, float, bool, type(None)})


@lru_cache(maxsize=None)
def _field_names(kind: type) -> tuple[str, ...]:
    return tuple(one.name for one in fields(kind))


def _packed(value: Any) -> Any:
    """:func:`stringify_paths` of what ``asdict`` gives for ``value``, in one pass."""
    kind = type(value)
    if kind in _PLAIN:
        return value
    if isinstance(value, dict):
        return {_packed(key): _packed(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [_packed(one) for one in value]
    if is_dataclass(value) and kind is not type:
        return {name: _packed(getattr(value, name)) for name in _field_names(kind)}
    return str(value) if isinstance(value, Path) else stringify_paths(deepcopy(value))


# In a packed config: its sub-agent entries hold only what the creature's config
# states. Without it, an entry's empty ``tools`` and false ``can_modify`` say nothing.
_STATED_ONLY = "subagents_stated_only"

# In a packed config: ``temperature`` and ``reasoning_effort`` are there only when
# the config writes them. Without it, these values of theirs say nothing.
_KNOBS_STATED_ONLY = "knobs_stated_only"
_UNSTATED_KNOBS = {"temperature": 0.7, "reasoning_effort": "medium"}


def pack_agent_config(c: AgentConfig) -> dict[str, Any]:
    """Convert an agent configuration to wire-safe primitives.

    The MCP servers for every creature are left out: they may hold keys, and wherever
    the config is unpacked, those of that machine are taken as they are then.
    """
    packed = _packed(c)
    packed["subagents"] = [
        {k: v for k, v in item.items() if v is not None} for item in packed["subagents"]
    ]
    packed[_STATED_ONLY] = packed[_KNOBS_STATED_ONLY] = True
    if packed["mcp_registry"] is not None:
        shared, packed["mcp_registry"] = packed["mcp_registry"], []
        packed["mcp_servers"] = [
            one for one in packed["mcp_servers"] if one not in shared
        ]
    return packed


def _unpack_subagent(item: dict[str, Any], stated_only: bool) -> SubAgentConfigItem:
    """Rebuild a sub-agent entry; see ``_STATED_ONLY``."""
    entry = SubAgentConfigItem(**item)
    if not stated_only:
        entry.tools = entry.tools or None
        entry.can_modify = entry.can_modify or None
    return entry


def unpack_agent_config(d: dict[str, Any]) -> AgentConfig:
    """Reconstruct an agent configuration from wire-safe primitives."""
    payload = dict(d)
    known = {f.name for f in fields(AgentConfig)}
    payload = {k: v for k, v in payload.items() if k in known}
    for block in ("memory", "history"):
        if isinstance(payload.get(block), dict):
            payload[block] = dict(payload[block])
    move_former_embedding(payload)
    # Earlier versions packed the shared servers too, and not which these were.
    if payload.get("mcp_registry", []) is not None:
        shared = load_global_mcp_servers()
        payload["mcp_registry"] = shared
        own = payload.get("mcp_servers") or []
        payload["mcp_servers"] = merge_identity_list(shared, own, "name")
    if not d.get(_KNOBS_STATED_ONLY):
        for knob, unstated in _UNSTATED_KNOBS.items():
            if payload.get(knob) == unstated:
                payload[knob] = None

    if "input" in payload and isinstance(payload["input"], dict):
        payload["input"] = InputConfig(**payload["input"])
    if isinstance(payload.get("spawn"), dict):
        stated = {f.name: payload["spawn"].get(f.name) for f in fields(SpawnConfig)}
        payload["spawn"] = SpawnConfig(**stated)
    if "output" in payload and isinstance(payload["output"], dict):
        out_dict = dict(payload["output"])
        named = out_dict.pop("named_outputs", {}) or {}
        out = OutputConfig(**out_dict)
        out.named_outputs = {name: OutputConfigItem(**v) for name, v in named.items()}
        payload["output"] = out
    for name, cls in _NESTED_LIST_FIELDS.items():
        if name in payload and isinstance(payload[name], list):
            payload[name] = [
                cls(**item) if isinstance(item, dict) else item
                for item in payload[name]
            ]
    if isinstance(payload.get("subagents"), list):
        payload["subagents"] = [
            (
                _unpack_subagent(item, bool(d.get(_STATED_ONLY)))
                if isinstance(item, dict)
                else item
            )
            for item in payload["subagents"]
        ]
    if payload.get("agent_path") is not None and isinstance(payload["agent_path"], str):
        payload["agent_path"] = Path(payload["agent_path"])
    return AgentConfig(**payload)


__all__ = [
    "pack_agent_config",
    "stringify_paths",
    "unpack_agent_config",
]
