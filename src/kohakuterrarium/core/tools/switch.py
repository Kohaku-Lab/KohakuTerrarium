"""The tools and sub-agents of an agent as lists, and turning one off or on."""

from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.tool.origin import BUILTIN_ORIGIN, ToolOrigin
from kohakuterrarium.packages.words import Said, said_by_package
from kohakuterrarium.utils.wording.language import with_words

FRAMEWORK_TOOL_EFFECTS: dict[str, str] = {
    "info": "the agent can no longer read tool and skill documentation",
    "skill": "the agent can no longer load procedural skills",
    "send_channel": "the creature can no longer send to its channels",
    "group_send": "the creature can no longer message its group",
}


def tool_switch_state(agent: Any, name: str) -> dict[str, Any]:
    """``{"origin": {kind, name, label}, "enabled": bool}`` for one tool of ``agent``."""
    registry = getattr(agent, "registry", None)
    get_origin = getattr(registry, "get_origin", None)
    origin = get_origin(name) if callable(get_origin) else None
    if not isinstance(origin, ToolOrigin):
        origin = BUILTIN_ORIGIN
    is_enabled = getattr(registry, "is_tool_enabled", None)
    return {
        "origin": origin.to_dict(),
        "enabled": bool(is_enabled(name)) if callable(is_enabled) else True,
    }


def switch_tool(
    agent: Any, name: str, enabled: bool | None, *, provider_native: bool | None = None
) -> dict[str, Any]:
    """Turn a registered tool on, off, or flip it (``enabled=None``).

    ``provider_native`` restricts the switch to provider-native tools (True)
    or ordinary tools (False). Raises :class:`NotFoundError` when no such
    tool is registered. Returns ``{"name", "enabled", "warning"}``.
    """
    registry = getattr(agent, "registry", None)
    tool = registry.get_tool(name) if registry is not None else None
    if tool is None or (
        provider_native is not None
        and bool(getattr(tool, "is_provider_native", False)) != provider_native
    ):
        raise NotFoundError(f"Unknown tool: {name!r}")
    target = (not agent.is_tool_enabled(name)) if enabled is None else bool(enabled)
    agent.set_tool_enabled(name, target)
    return {
        "name": name,
        "enabled": target,
        "warning": "" if target else framework_tool_warning(name),
    }


def switch_subagent(agent: Any, name: str, enabled: bool | None) -> dict[str, Any]:
    """Turn a sub-agent on, off, or flip it (``enabled=None``), as :func:`switch_tool`."""
    registry = getattr(agent, "registry", None)
    if registry is None or registry.get_subagent(name) is None:
        raise NotFoundError(f"Unknown sub-agent: {name!r}")
    target = (not agent.is_tool_enabled(name)) if enabled is None else bool(enabled)
    agent.set_tool_enabled(name, target)
    return {"name": name, "enabled": target, "warning": ""}


def subagent_inventory(agent: Any) -> list[dict[str, Any]]:
    """Every sub-agent of ``agent`` as a module: its origin, and whether it is on."""
    registry = getattr(agent, "registry", None)
    if registry is None:
        return []
    return [
        {
            "type": "subagent",
            "name": name,
            "description": registry.get_subagent(name).description,
            "schema": {},
            "options": {},
            "enabled": agent.is_tool_enabled(name),
            "origin": registry.get_subagent_origin(name).to_dict(),
            "description_i18n": _said(
                "subagent", name, {}, registry.get_subagent_origin(name).to_dict()
            ).about,
            "priority": None,
        }
        for name in sorted(registry.list_subagents())
    ]


def _said(
    module_type: str, name: str, schema: dict[str, Any], origin: dict[str, str]
) -> Said:
    """What the package it comes from says of it in other languages."""
    if origin["kind"] != "package":
        return Said()
    return said_by_package(module_type, name, schema, origin["name"])


def framework_tool_warning(name: str) -> str:
    """Warning text for turning off a framework tool; empty for other tools."""
    effect = FRAMEWORK_TOOL_EFFECTS.get(name)
    if not effect:
        return ""
    return f"Warning: {name!r} is a framework tool; while it is off, {effect}."


def agent_tool_inventory(agent: Any) -> list[dict[str, Any]]:
    """Return every ordinary (non provider-native) tool with origin and on/off state.

    Tools without runtime options carry an empty ``option_schema``. ``held_back_by``
    names the plugin that keeps a tool from the model now, whatever its switch says.
    """
    return _tools_of(agent, native=False)


def native_tool_inventory(agent: Any) -> list[dict[str, Any]]:
    """Return every tool that the model service runs, as :func:`agent_tool_inventory`."""
    return _tools_of(agent, native=True)


def usable_tools(agent: Any) -> int | None:
    """How many ordinary tools ``agent`` can use now: switched on, and kept back by no
    plugin. None for an agent without tools of KT."""
    registry = getattr(agent, "registry", None)
    if registry is None:
        return None
    names = [
        name
        for name in registry.list_tools()
        if not getattr(registry.get_tool(name), "is_provider_native", False)
        and registry.is_tool_enabled(name)
    ]
    return len(names) - len(_held_back(agent, names))


def _held_back(agent: Any, names: list[str]) -> dict[str, str]:
    """Those of ``names`` that a plugin keeps from the model now, each with the plugin."""
    held_back = getattr(getattr(agent, "plugins", None), "tools_held_back", None)
    return held_back(names) if callable(held_back) else {}


def _tools_of(agent: Any, *, native: bool) -> list[dict[str, Any]]:
    registry = getattr(agent, "registry", None)
    if registry is None:
        return []
    helper = getattr(agent, "native_tool_options" if native else "tool_options", None)
    declared = "provider_native_option_schema" if native else "runtime_option_schema"
    module_type = "native_tool" if native else "tool"
    held = _held_back(agent, registry.list_tools())
    out: list[dict[str, Any]] = []
    for name in registry.list_tools():
        tool = registry.get_tool(name)
        if tool is None or bool(getattr(tool, "is_provider_native", False)) != native:
            continue
        schema_fn = getattr(tool, declared, None)
        try:
            schema = (schema_fn() if callable(schema_fn) else {}) or {}
        except Exception:
            schema = {}
        state = tool_switch_state(agent, name)
        said = _said(module_type, name, schema, state["origin"])
        out.append(
            {
                "name": name,
                "description": getattr(tool, "description", "") or "",
                "description_i18n": said.about,
                "option_schema": with_words(schema, said.options),
                "values": helper.get(name) if helper and schema else {},
                "held_back_by": held.get(name, ""),
                **state,
            }
        )
    out.sort(key=lambda entry: entry["name"])
    return out


__all__ = [
    "agent_tool_inventory",
    "framework_tool_warning",
    "native_tool_inventory",
    "subagent_inventory",
    "switch_subagent",
    "switch_tool",
    "tool_switch_state",
    "usable_tools",
]
