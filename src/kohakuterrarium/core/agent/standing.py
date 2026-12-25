"""What stands over a creature until the user acts: a guard that fails, parts left out."""

from typing import Any

from kohakuterrarium.core.agent.left_out import parts_left_out
from kohakuterrarium.core.agent.part_notes import tell_or_keep
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.packages.installed.at_fault import package_of
from kohakuterrarium.session.file_note import GUARD_FAILED

# The kinds of what stands.
GUARD = "guard"
LEFT_OUT = "left_out"

_WORKS = "The plugin {plugin} works again."
_OFF = "The plugin {plugin}, which had failed, was switched off."
_AGAIN = "Calls that were refused because it failed can be made again."


def wire_guards(agent: Any) -> None:
    """Tell of a guard of ``agent`` that fails, and the model when it no longer does."""

    def broken(plugin: BasePlugin, error: str, tool: str) -> None:
        if getattr(agent, "_consumer_task", None) is None:
            return
        note = {"kind": GUARD_FAILED, "plugin": plugin.name, "error": error}
        if package := package_of(plugin):
            note["package"] = package
        tell_or_keep(agent, note)

    def over(plugin: str, off: bool) -> None:
        said = (_OFF if off else _WORKS).format(plugin=plugin)
        agent.add_slip(f"{said} {_AGAIN}", source=GUARD, key=plugin, any_branch=True)

    agent.plugins.guards.on_broken = broken
    agent.plugins.guards.on_over = over


def standing_of(agent: Any) -> list[dict[str, Any]]:
    """What stands over ``agent`` now, each with its ``kind``."""
    guards = getattr(getattr(agent, "plugins", None), "guards", None)
    found = [{"kind": GUARD, **one} for one in (guards.standing() if guards else ())]
    if parts := parts_left_out(agent):
        found.append({"kind": LEFT_OUT, "parts": [part.row() for part in parts]})
    return found


__all__ = ["GUARD", "LEFT_OUT", "standing_of", "wire_guards"]
