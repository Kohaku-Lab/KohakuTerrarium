"""Names that are known now and imported at their first use.

``deferred`` is for functions a module calls only on some of its paths,
``lazy_exports`` for a package that offers names of its submodules.
"""

import importlib
import sys
from collections.abc import Callable, Mapping
from operator import attrgetter
from typing import Any


def load(target: str) -> Any:
    """Import what ``"package.module:name"`` names; the name may be dotted."""
    module, _, name = target.partition(":")
    return attrgetter(name)(importlib.import_module(module))


class Deferred:
    """A function written as ``"package.module:name"``, imported when it is called."""

    __slots__ = ("target",)

    def __init__(self, target: str) -> None:
        self.target = target

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return load(self.target)(*args, **kwargs)

    def __repr__(self) -> str:
        return f"deferred({self.target!r})"


deferred = Deferred


def lazy_exports(
    package: str, exports: Mapping[str, str]
) -> tuple[Callable[[str], Any], Callable[[], list[str]]]:
    """The ``__getattr__`` and ``__dir__`` of a package that imports on demand.

    ``exports`` maps each public name to the module that defines it; a submodule
    under its own name stands for itself.
    """

    def __getattr__(name: str) -> Any:
        path = exports.get(name)
        if path is None:
            raise AttributeError(f"module {package!r} has no attribute {name!r}")
        module = importlib.import_module(path)
        value = module if path == f"{package}.{name}" else getattr(module, name)
        setattr(sys.modules[package], name, value)
        return value

    def __dir__() -> list[str]:
        return sorted({*vars(sys.modules[package]), *exports})

    return __getattr__, __dir__


__all__ = ["Deferred", "deferred", "lazy_exports", "load"]
