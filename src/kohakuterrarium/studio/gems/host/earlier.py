"""What a Gems remembers of earlier things: the plugin Agentic Memory of kt-biome."""

import asyncio
from typing import Any

from kohakuterrarium.bootstrap.plugins import load_plugin
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.resolve import declared_by
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.setup.start import STARTER_PACKAGE
from kohakuterrarium.terrarium.creature.modules import agent_toggle_plugin

PLUGIN = "agentic_memory"
# How far the package is: here, not installed, or one from before it had the plugin.
READY, MISSING, OLD = "ready", "missing", "old"


def standing() -> str:
    """Whether a Gems can remember here (requires blocking)."""
    if get_package_root(STARTER_PACKAGE) is None:
        return MISSING
    return READY if declared_by("plugins", PLUGIN) else OLD


def whose(gem: Gem) -> str:
    """The name of its memory, in all projects; a later Gems of its name has another."""
    return f"{gem.id}-{int(gem.state.created):x}"


def model_of(creature: Any) -> str:
    """The model that the user chose for the memory of ``creature``, else empty."""
    plugins = creature.agent.plugins if creature is not None else None
    plugin = plugins.get_plugin(PLUGIN) if plugins is not None else None
    return str((plugin.get_options() if plugin else {}).get("model") or "")


async def follow(agent: Any, gem: Gem) -> bool:
    """Switch the memory of ``agent`` as its user has set it; False while the plugin is
    still to come."""
    wanted = gem.settings.remembers
    if not wanted:
        await part(agent, gem)
        return True
    plugins = agent.plugins
    if plugins.get_plugin(PLUGIN) is None:
        if await asyncio.to_thread(standing) != READY:
            return False
        plugin = await asyncio.to_thread(load_plugin, PLUGIN)
        if plugin is None:
            return False
        await agent.add_plugin(plugin, enabled=False)
    options = plugins.get_plugin(PLUGIN).get_options()
    if options.get("identity") in (None, "", "auto"):
        agent.plugin_options.set(PLUGIN, {"identity": whose(gem)})
    if not plugins.is_enabled(PLUGIN):
        await agent_toggle_plugin(agent, PLUGIN, True, by_hand=False)
    gem.state.remembers = True
    return True


async def part(agent: Any, gem: Gem) -> None:
    """Switch off what :func:`follow` switched on; what is written stays."""
    if not gem.state.remembers:
        return
    gem.state.remembers = False
    plugin = agent.plugins.get_plugin(PLUGIN)
    if plugin is None:
        return
    await agent_toggle_plugin(agent, PLUGIN, False, by_hand=False)
    if plugin.get_options().get("identity") == whose(gem):
        agent.plugin_options.set(PLUGIN, {"identity": None})


__all__ = ["PLUGIN", "follow", "model_of", "part", "standing", "whose"]
