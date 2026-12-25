"""What stands over a creature until the user acts: a guard that fails, parts left out."""

from typing import Any

from kohakuterrarium.core.agent.notes.parts import tell_or_keep
from kohakuterrarium.core.config.foreign.left_out import parts_left_out
from kohakuterrarium.core.conversation.file_note import GUARD, GUARD_FAILED, LEFT_OUT
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.packages.installed.at_fault import package_of
from kohakuterrarium.utils.deferred import deferred

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")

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
    found = [
        {"kind": GUARD, **one, "said": in_all_languages(one["error"])}
        for one in (guards.standing() if guards else ())
    ]
    if parts := parts_left_out(agent):
        found.append({"kind": LEFT_OUT, "parts": [part.row() for part in parts]})
    return found


def notes_to_tell(agent: Any) -> list[str]:
    """What the config of ``agent`` says in vain, but for what a guard says of itself."""
    plugins = getattr(agent, "plugins", None)
    said = plugins.fault_notes() if plugins is not None else ()
    return [one for one in getattr(agent, "config_notes", ()) if one not in said]


__all__ = ["notes_to_tell", "standing_of", "wire_guards"]
