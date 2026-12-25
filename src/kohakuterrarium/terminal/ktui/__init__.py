"""ktui: KohakuTerrarium's terminal front end on kohakutui (inline, hybrid and full screen)."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "KtuiConfig": "kohakuterrarium.terminal.ktui.settings.remembered",
    "KtuiInput": "kohakuterrarium.terminal.ktui.input",
    "KtuiOutput": "kohakuterrarium.terminal.ktui.output",
    "KtuiShell": "kohakuterrarium.terminal.ktui.shell.shell",
    "CreatureView": "kohakuterrarium.terminal.ktui.view.view",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
