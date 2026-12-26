"""External creatures: creatures whose controller is an external agent harness.

Public facade; ``ExternalCreature`` is assembled in :mod:`.assembly` on first
use, so importing this package (or its leaf modules) stays light.
"""

from kohakuterrarium.utils.deferred import import_module

_EXPORTS = {
    "ExternalCreature": "kohakuterrarium.external.assembly",
    "ExternalHost": "kohakuterrarium.external.host.host",
    "ExternalModelHandle": "kohakuterrarium.external.handle",
    "ApprovalOption": "kohakuterrarium.external.types",
    "ExternalInput": "kohakuterrarium.external.types",
    "ExternalTool": "kohakuterrarium.external.types",
    "ExternalToolResult": "kohakuterrarium.external.types",
    "HookDecision": "kohakuterrarium.external.types",
    "INTERFACES": "kohakuterrarium.external.types",
}

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    module_path = _EXPORTS.get(name)
    if module_path is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_path), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
