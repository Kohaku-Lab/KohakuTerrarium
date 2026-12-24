"""Initialize new creatures from a single captured module-defaults snapshot."""

from typing import Any

from kohakuterrarium.llm.profiles.login_consent import ensure_recorded
from kohakuterrarium.studio.identity.module_defaults import load_defaults
from kohakuterrarium.studio.setup.approvals import decide, gate_defaults
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import (
    LocalTerrariumService,
    TerrariumService,
)


def session_defaults(watched: bool) -> dict[str, Any]:
    """The defaults a new session starts with.

    A session that a person sees also gets the approvals of this install. They and
    the logins it may read are settled with the first session of any kind, so that
    one nobody sees does not make a new install look like one in use.
    """
    ensure_recorded()
    decide()
    return load_defaults(watched=watched)


async def ask_first(engine: Terrarium, creature_id: str) -> None:
    """Give a creature that a person added by hand the approvals of this install."""
    service = LocalTerrariumService(engine)
    await initialize_modules(service, creature_id, gate_defaults())


async def initialize_modules(
    service: TerrariumService, creature_id: str, defaults: dict[str, Any]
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
            if key not in configured
        }
        if kind == "native_tool" and options:
            options = {**options, **configured}
        if options:
            await service.set_module_options(creature_id, kind, name, options)
        if (
            kind == "plugin"
            and "enabled" in saved
            and module.get("configured_enabled") is None
        ):
            await service.toggle_plugin(creature_id, name, saved["enabled"])
