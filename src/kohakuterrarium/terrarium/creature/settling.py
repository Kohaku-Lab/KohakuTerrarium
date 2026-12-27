"""The settings a creature is given when it is added, before it may work.

A mapping with ``defaults`` (module defaults, by kind and name) or ``plugins`` (the
options a parent passes on, by plugin; ``by_hand`` names those the user chose). Until the creature has them its session records
them with it, so that they also reach one whose process ended before it had them.
"""

from collections.abc import Mapping
from typing import Any, Protocol

from kohakuterrarium.core.agent.notes.limits import check_lost_limits
from kohakuterrarium.terrarium.creature.modules import (
    agent_list_modules,
    agent_set_module_options,
    agent_toggle_plugin,
)
from kohakuterrarium.terrarium.tools.inherit import take_options
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ModuleSettings(Protocol):
    """Who can read and change the modules of a creature."""

    async def list_modules(self, creature_id: str) -> list[dict[str, Any]]: ...

    async def set_module_options(
        self, creature_id: str, module_type: str, module_name: str, values: dict
    ) -> dict[str, Any]: ...

    async def toggle_plugin(
        self,
        creature_id: str,
        plugin_name: str,
        enabled: bool,
        *,
        by_hand: bool = True,
    ) -> dict[str, Any]: ...


async def give_settings(agent: Any, settings: Mapping[str, Any]) -> None:
    """Give the creature run by ``agent`` its settings; raises when it cannot have them."""
    defaults = settings.get("defaults") or {}
    await apply_defaults(_OwnModules(agent), "", defaults)
    for name, saved in (defaults.get("plugin") or {}).items():
        if agent.plugins.get_plugin(name) is not None:
            continue
        by_config = agent.lost_limits.is_in_config(name)
        if saved.get("enabled") if by_config is None else by_config:
            held = agent.lost_limits.carry(name, saved.get("options"), weaker=True)
            for holder, options in held.items():
                agent_set_module_options(agent, "plugin", holder, options)
                await agent_toggle_plugin(agent, holder, True, by_hand=False)
    check_lost_limits(agent)
    await take_options(
        agent, settings.get("plugins") or {}, settings.get("by_hand") or ()
    )


async def apply_defaults(
    service: ModuleSettings, creature_id: str, defaults: Mapping[str, Any]
) -> None:
    """Apply defaults to available modules, preserving explicit creature fields."""
    if not defaults:
        return
    for module in await service.list_modules(creature_id):
        kind, name = module["type"], module["name"]
        saved = defaults.get(kind, {}).get(name, {})
        if not saved:
            continue
        configured = module.get("configured_options", {})
        options = {
            key: value
            for key, value in saved.get("options", {}).items()
            if key not in configured and key in module.get("schema", saved["options"])
        }
        if left := saved.get("options", {}).keys() - options.keys() - configured.keys():
            logger.info("a default is not known there", of=name, options=sorted(left))
        if kind == "native_tool" and options:
            options = {**options, **configured}
        if options:
            await service.set_module_options(creature_id, kind, name, options)
        if (
            kind == "plugin"
            and "enabled" in saved
            and module.get("configured_enabled") is None
        ):
            await service.toggle_plugin(
                creature_id, name, saved["enabled"], by_hand=False
            )


class _OwnModules:
    """The modules of one agent of this process."""

    def __init__(self, agent: Any) -> None:
        self._agent = agent

    async def list_modules(self, _creature_id: str) -> list[dict[str, Any]]:
        return agent_list_modules(self._agent)

    async def set_module_options(
        self, _creature_id: str, module_type: str, module_name: str, values: dict
    ) -> dict[str, Any]:
        return agent_set_module_options(self._agent, module_type, module_name, values)

    async def toggle_plugin(
        self,
        _creature_id: str,
        plugin_name: str,
        enabled: bool,
        *,
        by_hand: bool = True,
    ) -> dict[str, Any]:
        return await agent_toggle_plugin(
            self._agent, plugin_name, enabled, by_hand=by_hand
        )


__all__ = ["ModuleSettings", "apply_defaults", "give_settings"]
