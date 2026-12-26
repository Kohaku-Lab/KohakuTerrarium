"""Per-kind codegen dispatch.

Dispatches each module kind to a code generator that scaffolds new source,
updates supported structures, and extracts editor form state. Unsafe structured
updates raise ``RoundTripError`` so adapters can fall back to raw-source editing.
A generator, and the parser it needs, is loaded when it is first asked for.
"""

from kohakuterrarium.utils.deferred import import_module
from kohakuterrarium.studio.editors.codegen.contract import Codegen, RoundTripError

_MODULES = {
    "tools": "tool",
    "subagents": "subagent",
    "plugins": "plugin",
    "triggers": "trigger",
    "inputs": "io",
    "outputs": "io",
}


def get_codegen(kind: str) -> Codegen:
    """Return the code generator for a module kind, rejecting unknown kinds."""
    if kind not in _MODULES:
        raise ValueError(f"unknown module kind: {kind!r}")
    return import_module(f"kohakuterrarium.studio.editors.codegen.{_MODULES[kind]}")


__all__ = ["RoundTripError", "get_codegen"]
