"""Idempotent tool + prompt-plugin injection for Drive-enabled creatures.

Drive-enabled terrariums install self-service tools and the runtime prompt plugin
on created, adopted, or elevated creatures. Installation uses the agent's normal
extension APIs so tools become executable and prompt changes become visible
immediately. Reinstallation replaces tools and refreshes the existing plugin
snapshot instead of duplicating state. Drive-disabled and standalone agents are
unchanged.
"""

from functools import partial
from typing import Any

from kohakuterrarium.core.agent.tools.gate import one_prompt_refresh
from kohakuterrarium.terrarium.drive.prompt import DriveRuntimePromptPlugin
from kohakuterrarium.terrarium.drive.snapshot.snapshot import EnabledRegistrySnapshot
from kohakuterrarium.terrarium.drive.tools.self_service import (
    SELF_SERVICE_TOOL_NAMES,
    build_self_service_tools,
)
from kohakuterrarium.terrarium.drive.tools.group import build_group_drive_tools
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_PROMPT_PLUGIN_NAME = "drive_runtime"


async def install_drive_runtime(
    agent: Any,
    runtime: Any,
    *,
    privileged: bool = False,
    creature_id: str | None = None,
) -> None:
    """Install or refresh Drive tools and prompt state on an agent.

    ``privileged`` adds the tools that manage the drives of the whole graph.
    With ``creature_id`` a user interrupt pauses the drives of that creature that go on
    by themselves, the agent's user turns resume those, its other turns end the pause
    of idle ones, and it is not compacted while idle shortly before a drive goes on.
    """
    add_tool = getattr(agent, "add_tool", None)
    if not callable(add_tool):
        return
    snapshot = runtime.snapshot
    with one_prompt_refresh(agent):
        for tool in build_self_service_tools():
            add_tool(tool)
        if privileged:
            for tool in build_group_drive_tools():
                add_tool(tool)
        await _install_prompt_plugin(agent, snapshot)
    plugins = getattr(agent, "plugins", None)
    plugin = plugins.get_plugin(_PROMPT_PLUGIN_NAME) if plugins is not None else None
    if creature_id is not None and hasattr(plugin, "set_turn_callbacks"):
        plugin.set_turn_callbacks(
            partial(runtime.on_user_turn, creature_id),
            partial(runtime.on_other_turn, creature_id),
            partial(runtime.on_stopped_by_user, creature_id),
        )
    idle = getattr(agent, "idle_compaction", None)
    if creature_id is not None and idle is not None:
        idle.wakes["drives"] = partial(runtime.next_turn_at, creature_id)


async def _install_prompt_plugin(
    agent: Any, snapshot: EnabledRegistrySnapshot | None
) -> None:
    plugins = getattr(agent, "plugins", None)
    existing = plugins.get_plugin(_PROMPT_PLUGIN_NAME) if plugins is not None else None
    if existing is not None:
        # Preserve plugin identity so refreshes do not duplicate runtime state.
        if hasattr(existing, "set_snapshot"):
            existing.set_snapshot(snapshot)
        refresh = getattr(agent, "refresh_system_prompt", None)
        if callable(refresh):
            refresh()
        return
    add_plugin = getattr(agent, "add_plugin", None)
    if not callable(add_plugin):
        return
    await add_plugin(DriveRuntimePromptPlugin(snapshot))


def refresh_drive_prompt(agent: Any, snapshot: EnabledRegistrySnapshot | None) -> None:
    """Refresh the installed Drive prompt plugin with a registry snapshot."""
    plugins = getattr(agent, "plugins", None)
    plugin = plugins.get_plugin(_PROMPT_PLUGIN_NAME) if plugins is not None else None
    if plugin is None:
        return
    if hasattr(plugin, "set_snapshot"):
        plugin.set_snapshot(snapshot)
    refresh = getattr(agent, "refresh_system_prompt", None)
    if callable(refresh):
        refresh()


def has_drive_injection(agent: Any) -> bool:
    """Return whether every self-service Drive tool is installed."""
    registry = getattr(agent, "registry", None)
    get_tool = getattr(registry, "get_tool", None)
    if not callable(get_tool):
        return False
    return all(get_tool(name) is not None for name in SELF_SERVICE_TOOL_NAMES)


__all__ = [
    "has_drive_injection",
    "install_drive_runtime",
    "refresh_drive_prompt",
]
