"""Export output protocols, base classes, and routers."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "BaseOutputModule": "kohakuterrarium.modules.output.base",
    "OutputModule": "kohakuterrarium.modules.output.base",
    "OutputRouter": "kohakuterrarium.modules.output.router.router",
    "MultiOutputRouter": "kohakuterrarium.modules.output.router.multi",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
