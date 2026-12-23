"""Functions of installed packages that run where the creatures are (``ui.node``)."""

import inspect
import threading
from types import ModuleType
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.packages.slots.refs import import_package_module
from kohakuterrarium.packages.slots.ui import get_package_ui
from kohakuterrarium.studio.node.owners import as_plain_data
from kohakuterrarium.terrarium.service.node.registry import node_op

# Per package its module, and the fingerprint of the package it was imported at.
_modules: dict[str, tuple[tuple, ModuleType]] = {}
_lock = threading.Lock()


def _module(package: str) -> ModuleType:
    slot = get_package_ui(package)
    if slot is None or not slot.node:
        raise NotFoundError(f"The package {package} has no ui.node in its manifest")
    with _lock:
        known = _modules.get(package)
        if known is None or known[0] != slot.fingerprint:
            module = import_package_module(package, slot.node, reload=known is not None)
            known = _modules[package] = (slot.fingerprint, module)
    return known[1]


@node_op("package.call")
async def call(
    service: Any, *, package: str, function: str, args: dict[str, Any]
) -> Any:
    """Run ``function(engine, **args)`` of a package's ``ui.node`` module."""
    module = _module(package)
    found = getattr(module, function, None)
    own = getattr(found, "__module__", None) == module.__name__
    if function.startswith("_") or not inspect.isfunction(found) or not own:
        raise NotFoundError(f"{module.__name__} has no function {function!r}")
    answer = found(service.engine, **args)
    return as_plain_data(await answer if inspect.isawaitable(answer) else answer)


__all__ = ["call"]
