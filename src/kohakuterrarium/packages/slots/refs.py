"""Import what a package's ``ui:`` slot names."""

import importlib
import sys
from types import ModuleType
from typing import Any

from kohakuterrarium.packages.resolve import ensure_package_importable


def import_package_module(
    package: str, name: str, *, reload: bool = False
) -> ModuleType:
    """The module ``name`` of a package; ``reload`` re-imports a cached one."""
    ensure_package_importable(package)
    module = sys.modules.get(name)
    if module is None:
        return importlib.import_module(name)
    return importlib.reload(module) if reload else module


def import_package_ref(package: str, ref: str, *, reload: bool = False) -> Any:
    """Return what a ``module:attribute`` reference names."""
    module_name, _, attr = ref.partition(":")
    return getattr(import_package_module(package, module_name, reload=reload), attr)


__all__ = ["import_package_module", "import_package_ref"]
