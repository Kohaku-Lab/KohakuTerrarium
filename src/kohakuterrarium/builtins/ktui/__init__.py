"""ktui: KohakuTerrarium's terminal front end on kohakutui (inline, hybrid and full screen)."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "KtuiConfig": "kohakuterrarium.builtins.ktui.config",
    "KtuiInput": "kohakuterrarium.builtins.ktui.input",
    "KtuiOutput": "kohakuterrarium.builtins.ktui.output",
    "KtuiShell": "kohakuterrarium.builtins.ktui.shell",
    "CreatureView": "kohakuterrarium.builtins.ktui.view",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
