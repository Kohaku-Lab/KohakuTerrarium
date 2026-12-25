"""Give every creature in a graph the group tools it may use."""

from typing import Any

# Importing a tool module registers its tools in the catalog.
import kohakuterrarium.terrarium.tools.channel as _channel_mod  # noqa: F401
import kohakuterrarium.terrarium.tools.lifecycle as _lifecycle_mod  # noqa: F401
import kohakuterrarium.terrarium.tools.send as _send_mod  # noqa: F401
import kohakuterrarium.terrarium.tools.spawn.spawn as _spawn_mod  # noqa: F401
import kohakuterrarium.terrarium.tools.status as _status_mod  # noqa: F401
import kohakuterrarium.terrarium.tools.wire as _wire_mod  # noqa: F401
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.terrarium.spawn.budget import may_spawn
from kohakuterrarium.terrarium.tools.context import engine_is_in_cluster, engine_of

SPAWN_TOOL_NAME = "group_add_node"

#: Every group tool; each call asks ``tools/permission.py`` what it may do.
GROUP_TOOL_NAMES: tuple[str, ...] = (
    "send_channel",
    "group_send",
    "group_status",
    SPAWN_TOOL_NAME,
    "group_remove_node",
    "group_control_node",
    "group_channel",
    "group_wire",
)


def sync_group_tools(creature: Any) -> None:
    """Register the group tools, the spawn tool only while it may spawn.

    A host whose registry or executor cannot take a tool keeps what it has.
    """
    spawns = may_spawn(creature)
    names = [name for name in GROUP_TOOL_NAMES if spawns or name != SPAWN_TOOL_NAME]
    changed = _register_named(creature.agent, tuple(names))
    if spawns:
        changed = _offer_machines(creature.agent) or changed
    if not spawns:
        changed = _unregister(creature.agent, SPAWN_TOOL_NAME) or changed
    refresh = getattr(creature.agent, "refresh_system_prompt", None)
    if changed and callable(refresh):
        try:
            refresh()
        except Exception:
            pass


def _offer_machines(agent: Any) -> bool:
    """Let the spawn tool name machines only where a host connects them."""
    get_tool = getattr(getattr(agent, "registry", None), "get_tool", None)
    tool = get_tool(SPAWN_TOOL_NAME) if callable(get_tool) else None
    if not isinstance(tool, _spawn_mod.GroupAddNodeTool):
        return False
    environment = getattr(agent, "environment", None)
    engine = engine_of(environment) if environment is not None else None
    linked = getattr(engine, "_group_link", None) is not None
    offered = linked and engine_is_in_cluster(engine)
    changed = tool.names_machines != offered
    tool.names_machines = offered
    return changed


def _unregister(agent: Any, name: str) -> bool:
    """Take a tool off the agent's registry and executor."""
    removed = False
    for owner in (getattr(agent, "registry", None), getattr(agent, "executor", None)):
        unregister = getattr(owner, "unregister_tool", None)
        if callable(unregister):
            removed = bool(unregister(name)) or removed
    return removed


def _register_named(agent: Any, names: tuple[str, ...]) -> bool:
    """Register missing tools with the registry and executor; report any change."""
    registry = getattr(agent, "registry", None)
    executor = getattr(agent, "executor", None)
    register = getattr(registry, "register_tool", None)
    get_tool = getattr(registry, "get_tool", None)
    if not callable(register):
        return False
    registered_any = False
    for name in names:
        if callable(get_tool) and get_tool(name) is not None:
            continue
        tool = get_builtin_tool(name)
        if tool is None:
            continue
        try:
            register(tool)
        except Exception:
            continue
        registered_any = True
        if executor is not None:
            try:
                executor.register_tool(tool)
            except Exception:
                pass
    return registered_any
