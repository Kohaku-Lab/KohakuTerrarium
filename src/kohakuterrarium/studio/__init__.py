"""Studio management facade and optional Terrarium integrations."""

from kohakuterrarium.studio import hooks as _hooks
from kohakuterrarium.utils.deferred import import_module

_hooks.register_group_hooks()

_EXPORTS = {"Studio": "kohakuterrarium.studio.studio"}

__all__ = ["Studio"]


def __getattr__(name: str):
    module_path = _EXPORTS.get(name)
    if module_path is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_path), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
