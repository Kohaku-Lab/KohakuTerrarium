"""Expose the interactive tool-approval plugin."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "PermGatePlugin": "kohakuterrarium.builtins.plugins.permgate.plugin",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
