"""Names that are known now and imported at their first use.

``deferred`` is for functions a module calls only on some of its paths,
``deferred_module`` for a whole module it needs only there, ``lazy_exports`` for
a package that offers names of its submodules. All of them import through
``import_module``, which any thread may call at any time.
"""

import importlib
import sys
import threading
from collections.abc import Callable, Mapping
from operator import attrgetter
from types import ModuleType
from typing import Any

# Two threads that import a package and a module of it at the same moment wait for each
# other until Python ends one of them with an error, so one thread imports at a time.
_importing = threading.RLock()
_IMPORT_SYSTEM = "importlib._bootstrap"
_TRIES = 10


def import_module(name: str) -> ModuleType:
    """The module ``name``, imported while no other thread imports through here."""
    module = sys.modules.get(name)
    spec = getattr(module, "__spec__", None)
    if module is not None and not getattr(spec, "_initializing", False):
        return module
    if not _importing.acquire(blocking=False):
        if _is_inside_an_import():
            # Whoever has the lock may be waiting for the module this thread is at.
            return importlib.import_module(name)
        _importing.acquire()
    try:
        return _import(name)
    finally:
        _importing.release()


def _import(name: str) -> ModuleType:
    """Import ``name``, again when an ``import`` of another thread was in the way."""
    for _ in range(_TRIES):
        try:
            return importlib.import_module(name)
        except RuntimeError as exc:
            if type(exc).__name__ != "_DeadlockError" or _is_inside_an_import():
                raise
    return importlib.import_module(name)


def _is_inside_an_import() -> bool:
    """Whether this thread is running the code of a module that is being imported."""
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_globals.get("__name__") == _IMPORT_SYSTEM:
            return True
        frame = frame.f_back
    return False


def load(target: str) -> Any:
    """Import what ``"package.module:name"`` names; the name may be dotted."""
    module, _, name = target.partition(":")
    return attrgetter(name)(import_module(module))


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


class DeferredModule:
    """A module written by its name, imported when one of its names is used."""

    __slots__ = ("target",)

    def __init__(self, target: str) -> None:
        object.__setattr__(self, "target", target)

    def __getattr__(self, name: str) -> Any:
        return getattr(import_module(self.target), name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(import_module(self.target), name, value)

    def __delattr__(self, name: str) -> None:
        delattr(import_module(self.target), name)

    def __repr__(self) -> str:
        return f"deferred_module({self.target!r})"


deferred_module = DeferredModule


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
        module = import_module(path)
        value = module if path == f"{package}.{name}" else getattr(module, name)
        setattr(sys.modules[package], name, value)
        return value

    def __dir__() -> list[str]:
        return sorted({*vars(sys.modules[package]), *exports})

    return __getattr__, __dir__


__all__ = [
    "Deferred",
    "DeferredModule",
    "deferred",
    "deferred_module",
    "import_module",
    "lazy_exports",
    "load",
]
