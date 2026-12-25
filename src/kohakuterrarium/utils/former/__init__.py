"""Finds what an older KohakuTerrarium had elsewhere at the place where it is now.

``places.json`` is the one table: ``modules`` names the present place of a former
module and of all below it, ``names`` where a function or class of a module is that did
not go with it, ``instead`` what does the work of something that is gone. All places are
relative to ``kohakuterrarium``, but for those in ``instead``.
"""

import importlib
import importlib.util
import json
import sys
from functools import cache
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_ROOT = "kohakuterrarium"
_HERE = Path(__file__).resolve()
_told: set[str] = set()


@cache
def places() -> dict[str, dict[str, Any]]:
    """The table of former places (blocking)."""
    return json.loads(_HERE.with_name("places.json").read_text(encoding="utf-8"))


def module_now(module: str) -> str:
    """Where the former ``module`` is now, or ``""`` when the table does not say."""
    known, below = places()["modules"], ""
    place = module.removeprefix(f"{_ROOT}.")
    while place:
        if now := known.get(place):
            found = f"{_ROOT}.{now}{below}"
            return found if not below or _exists(found) else ""
        place, _, leaf = place.rpartition(".")
        below = f".{leaf}{below}"
    return ""


def _name_now(module: str, name: str) -> tuple[str, str] | None:
    """The module that has ``name`` of the former or present ``module``, and its name there."""
    row = places()["names"].get(module.removeprefix(f"{_ROOT}."), {})
    if not (now := row.get(name)):
        return None
    place, _, other = now.partition(":")
    return f"{_ROOT}.{place}", other or name


def name_now(used: str) -> str:
    """What took the place of the former module or name ``used``, or ``""``.

    For a name that is gone it is the module that took the place of its module.
    """
    if instead := places()["instead"].get(used.removeprefix(f"{_ROOT}.")):
        return instead
    module, _, name = used.rpartition(".")
    if now := _name_now(module, name):
        return ".".join(now)
    if now := module_now(used):
        return now
    home = module_now(module)
    return f"{home}.{name}" if home and hasattr(_load(home), name) else home


def find_spec(name: str) -> ModuleSpec | None:
    """The spec of the former module ``name``.

    ``from package import name`` asks this way too, for a package without ``name``; one
    that is elsewhere is put into the package.
    """
    package, _, leaf = name.rpartition(".")
    if now := _name_now(package, leaf):
        home = sys.modules.get(package)
        if home is not None:
            setattr(home, leaf, _taken(package, leaf, *now))
        return None
    if module_now(name) or name.removeprefix(f"{_ROOT}.") in places()["names"]:
        return ModuleSpec(name, _FormerModule(), is_package=True)
    return None


class _FormerModule:
    """Makes a module at a former place, which has everything from the present one."""

    def create_module(self, spec: ModuleSpec) -> None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        def __getattr__(name: str) -> Any:
            return _attribute(module.__name__, name)

        module.__getattr__ = __getattr__


def _attribute(module: str, name: str) -> Any:
    if now := _name_now(module, name):
        return _taken(module, name, *now)
    place = module_now(module)
    if place and name == "__all__":
        home = _load(place)
        return getattr(home, name, [one for one in vars(home) if one[0] != "_"])
    if not place or name.startswith("__") or not hasattr(_load(place), name):
        raise AttributeError(f"module {module!r} has no attribute {name!r}")
    return _taken(module, name, place, name)


def _taken(module: str, name: str, place: str, name_there: str) -> Any:
    value = getattr(_load(place), name_there)
    if module not in _told:
        _told.add(module)
        by = _asked_by()
        logger.warning(
            f"{module}.{name} is {place}.{name_there} now; the former place still works",
            **({"used_in": by} if by else {}),
        )
    return value


def _asked_by() -> str:
    """The file outside KohakuTerrarium whose import is being answered, or ``""``."""
    frame = sys._getframe(1)
    while frame is not None:
        file = frame.f_code.co_filename
        if not file.startswith("<frozen ") and "importlib" not in Path(file).parts:
            if not Path(file).is_relative_to(_HERE.parents[2]):
                return file
        frame = frame.f_back
    return ""


def _load(module: str) -> ModuleType:
    return importlib.import_module(module)


def _exists(module: str) -> bool:
    try:
        spec = importlib.util.find_spec(module)
    except ModuleNotFoundError:
        return False
    return spec is not None and spec.origin is not None


__all__ = ["find_spec", "module_now", "name_now", "places"]
