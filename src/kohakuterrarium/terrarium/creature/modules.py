"""The configurable modules of a creature: plugins, tools, sub-agents, MCP servers."""

from typing import Any

from kohakuterrarium.builtins.plugin_catalog import resolve_plugin_specs
from kohakuterrarium.core.agent.history.selection import persist_plugin_selection
from kohakuterrarium.core.agent.notes.limits import check_lost_limits
from kohakuterrarium.core.agent.tools.enablement import switch_tool
from kohakuterrarium.core.agent.tools.options import (
    agent_set_tool_options,
    agent_tool_inventory,
)
from kohakuterrarium.core.tools.switch import (
    native_tool_inventory as agent_native_tool_inventory,
    subagent_inventory,
    switch_subagent,
)
from kohakuterrarium.modules.plugin.listing import same_place
from kohakuterrarium.utils.wording.language import with_words


def agent_get_native_tool_options(agent: Any) -> dict[str, dict[str, Any]]:
    helper = getattr(agent, "native_tool_options", None)
    if helper is None:
        return {}
    return helper.list()


def agent_set_native_tool_options(
    agent: Any,
    tool: str,
    values: dict[str, Any],
) -> dict[str, Any]:
    helper = getattr(agent, "native_tool_options", None)
    if helper is None:
        raise ValueError("agent has no native_tool_options helper")
    return helper.set(tool, values or {})


# ---------------------------------------------------------------------------
# Plugins
# ---------------------------------------------------------------------------


def agent_list_plugins(agent: Any) -> list[dict[str, Any]]:
    pm = getattr(agent, "plugin_manager", None) or getattr(agent, "plugins", None)
    if pm is None:
        return []
    list_fn = getattr(pm, "list_plugins", None) or getattr(pm, "list", None)
    if not callable(list_fn):
        return []
    out: list[dict[str, Any]] = []
    for entry in list_fn():
        if isinstance(entry, dict):
            out.append(entry)
        else:
            out.append(
                {
                    "name": getattr(entry, "name", str(entry)),
                    "enabled": bool(getattr(entry, "enabled", True)),
                }
            )
    return out


def agent_plugin_inventory(agent: Any) -> list[dict[str, Any]]:
    """Enriched plugin list with option schema + current values.

    Drives the schema-aware options editor in the frontend.
    """
    pm = getattr(agent, "plugins", None)
    if pm is None or not hasattr(pm, "list_plugins_with_options"):
        return []
    return pm.list_plugins_with_options()


def agent_get_plugin_options(agent: Any, plugin_name: str) -> dict[str, Any]:
    """Return ``{name, schema, options}`` for one plugin.  Raises
    ``KeyError`` when the plugin isn't registered."""
    pm = getattr(agent, "plugins", None)
    if pm is None:
        raise KeyError(plugin_name)
    plugin = pm.get_plugin(plugin_name)
    if plugin is None:
        raise KeyError(plugin_name)
    schema_fn = getattr(type(plugin), "option_schema", None)
    schema: dict[str, dict[str, Any]] = {}
    if callable(schema_fn):
        try:
            schema = schema_fn() or {}
        except Exception:
            schema = {}
    values = plugin.get_options() if hasattr(plugin, "get_options") else {}
    schema = with_words(schema, getattr(plugin, "option_words", {}))
    return {"name": plugin_name, "schema": schema, "options": values}


def agent_set_plugin_options(
    agent: Any,
    plugin_name: str,
    values: dict[str, Any],
) -> dict[str, Any]:
    helper = getattr(agent, "plugin_options", None)
    if helper is None:
        raise ValueError("agent has no plugin_options helper")
    return helper.set(plugin_name, values or {})


async def agent_toggle_plugin(
    agent: Any,
    plugin_name: str,
    enabled: bool | None = None,
    *,
    by_hand: bool = True,
) -> dict[str, Any]:
    """Set a plugin's enabled state.  Returns ``{name, enabled}``.

    ``enabled=None`` flips the current state; an explicit bool sets it
    to that target (idempotent — the studio/HTTP surface posts a desired
    state, not a flip request). Raises ``KeyError`` if the creature has
    no plugin registered under ``plugin_name`` — a name the creature
    doesn't have is a 404, never a fabricated success. ``by_hand`` is
    False where stored settings are applied and no user asked just now.
    """
    pm = getattr(agent, "plugins", None)
    if pm is None:
        raise ValueError("No plugins loaded")
    if pm.get_plugin(plugin_name) is None:
        raise KeyError(plugin_name)
    target = (not pm.is_enabled(plugin_name)) if enabled is None else enabled
    if target:
        pm.enable(plugin_name, by_hand=by_hand)
        if hasattr(pm, "load_pending"):
            await pm.load_pending()
    else:
        pm.disable(plugin_name, by_hand=by_hand)
    # Persist the enabled set so a resume can restore it. Best-effort:
    # persist_plugin_selection swallows persistence failures.
    persist_plugin_selection(
        agent,
        [p["name"] for p in pm.list_plugins() if p.get("enabled")],
    )
    check_lost_limits(agent)
    return {"name": plugin_name, "enabled": target}


# ---------------------------------------------------------------------------
# Module catalog — unified plugin / native_tool / tool / sub-agent / MCP dispatch.
# Pure agent-touch; mirrors ``studio.sessions.creature_modules`` layout
# so studio shims can re-export from here without re-implementing.
# ---------------------------------------------------------------------------


def agent_list_modules(agent: Any) -> list[dict[str, Any]]:
    """Return every configurable module across all known types."""
    out: list[dict[str, Any]] = []
    out.extend(_inventory_plugins(agent))
    out.extend(_inventory_native_tools(agent))
    out.extend(_inventory_tools(agent))
    out.extend(subagent_inventory(agent))
    out.extend(mcp_inventory(agent))
    config = getattr(agent, "config", None)
    plugin_specs = resolve_plugin_specs(getattr(config, "default_plugins", []))
    plugin_specs.extend(getattr(config, "plugins", []))
    configured_plugins = {
        spec["name"]: spec
        for spec in plugin_specs
        if isinstance(spec, dict) and spec.get("name")
    }
    for entry in out:
        name = entry["name"]
        if entry["type"] == "plugin":
            spec = configured_plugins.get(name)
            entry["configured_options"] = {
                key: value
                for key, value in (spec.get("options", {}) if spec else {}).items()
                if key in entry["schema"]
            }
            entry["configured_enabled"] = spec.get("enabled", True) if spec else None
        elif entry["type"] == "mcp":
            entry["configured_options"] = {}
        else:
            tool = agent.registry.get_tool(name)
            entry["configured_options"] = dict(
                getattr(getattr(tool, "config", None), "extra", {}) or {}
            )
            entry["configured_options"] = {
                key: value
                for key, value in entry["configured_options"].items()
                if key in entry["schema"]
            }
            if entry["type"] == "native_tool":
                entry["options"] = {**entry["configured_options"], **entry["options"]}
    return out


def mcp_inventory(agent: Any) -> list[dict[str, Any]]:
    """The MCP servers of a creature, those that are off among them."""
    look = getattr(agent, "mcp_inventory", None)
    return look() if callable(look) else []


def agent_get_module_options(agent: Any, module_type: str, name: str) -> dict[str, Any]:
    if module_type == "plugin":
        payload = agent_get_plugin_options(agent, name)
        return {
            "type": "plugin",
            "name": payload["name"],
            "schema": payload["schema"],
            "options": payload["options"],
        }
    if module_type == "native_tool":
        for entry in agent_native_tool_inventory(agent):
            if entry["name"] == name:
                return {
                    "type": "native_tool",
                    "name": name,
                    "schema": entry.get("option_schema", {}),
                    "options": entry.get("values", {}),
                }
        raise KeyError(name)
    if module_type == "tool":
        for entry in agent_tool_inventory(agent):
            if entry["name"] == name:
                return {
                    "type": "tool",
                    "name": name,
                    "schema": entry.get("option_schema", {}),
                    "options": entry.get("values", {}),
                }
        raise KeyError(name)
    if module_type == "subagent":
        if agent.registry.get_subagent(name) is None:
            raise KeyError(name)
        return {"type": "subagent", "name": name, "schema": {}, "options": {}}
    if module_type == "mcp":
        if name not in agent.mcp_servers():
            raise KeyError(name)
        return {"type": "mcp", "name": name, "schema": {}, "options": {}}
    raise ValueError(f"Unknown module type: {module_type!r}")


def agent_set_module_options(
    agent: Any,
    module_type: str,
    name: str,
    values: dict[str, Any],
) -> dict[str, Any]:
    if module_type == "plugin":
        return agent_set_plugin_options(agent, name, values or {})
    if module_type == "native_tool":
        return agent_set_native_tool_options(agent, name, values or {})
    if module_type == "tool":
        return agent_set_tool_options(agent, name, values or {})
    raise ValueError(f"Unknown module type: {module_type!r}")


async def agent_toggle_module(
    agent: Any, module_type: str, name: str, enabled: bool | None = None
) -> dict[str, Any]:
    """Turn a module on or off, or flip it (``enabled=None``)."""
    if module_type == "plugin":
        return await agent_toggle_plugin(agent, name, enabled)
    if module_type in {"native_tool", "tool"}:
        return switch_tool(
            agent, name, enabled, provider_native=module_type == "native_tool"
        )
    if module_type == "subagent":
        return switch_subagent(agent, name, enabled)
    if module_type == "mcp":
        return await switch_mcp_server(agent, name, enabled)
    raise ValueError(f"Unknown module type: {module_type!r}")


async def switch_mcp_server(
    agent: Any, name: str, enabled: bool | None
) -> dict[str, Any]:
    """Turn an MCP server on or off for this creature, or flip it (``enabled=None``)."""
    if (server := agent.mcp_servers().get(name)) is None:
        raise KeyError(name)
    target = (not server.enabled) if enabled is None else bool(enabled)
    await agent.set_mcp_server_enabled(name, target)
    return {"name": name, "enabled": target, "warning": ""}


def _inventory_plugins(agent: Any) -> list[dict[str, Any]]:
    return [
        {
            "type": "plugin",
            "name": entry["name"],
            "description": entry.get("description", ""),
            "description_i18n": entry.get("description_i18n", {}),
            "schema": entry.get("schema", {}),
            "options": entry.get("options", {}),
            "enabled": entry.get("enabled", True),
            "priority": entry.get("priority"),
            **same_place(entry),
            "standing": entry.get("standing", ""),
            "gaps": entry.get("gaps", []),
        }
        for entry in agent_plugin_inventory(agent)
    ]


def _inventory_native_tools(agent: Any) -> list[dict[str, Any]]:
    return [
        {
            "type": "native_tool",
            "name": entry["name"],
            "description": entry.get("description", ""),
            "description_i18n": entry.get("description_i18n", {}),
            "schema": entry.get("option_schema", {}),
            "options": entry.get("values", {}),
            "enabled": entry.get("enabled", True),
            "held_back_by": entry.get("held_back_by", ""),
            "origin": entry.get("origin"),
        }
        for entry in agent_native_tool_inventory(agent)
    ]


def _inventory_tools(agent: Any) -> list[dict[str, Any]]:
    return [
        {
            "type": "tool",
            "name": entry["name"],
            "description": entry.get("description", ""),
            "description_i18n": entry.get("description_i18n", {}),
            "schema": entry.get("option_schema", {}),
            "options": entry.get("values", {}),
            "enabled": entry.get("enabled", True),
            "held_back_by": entry.get("held_back_by", ""),
            "origin": entry.get("origin"),
        }
        for entry in agent_tool_inventory(agent)
    ]


__all__ = [
    "agent_get_module_options",
    "agent_get_native_tool_options",
    "agent_get_plugin_options",
    "agent_list_modules",
    "agent_list_plugins",
    "agent_native_tool_inventory",
    "agent_plugin_inventory",
    "agent_set_module_options",
    "agent_set_native_tool_options",
    "agent_set_plugin_options",
    "agent_toggle_module",
    "agent_toggle_plugin",
    "mcp_inventory",
    "switch_mcp_server",
]
