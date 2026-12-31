"""Tells of code from outside that uses a part of another KohakuTerrarium."""

import os
import re
from pathlib import Path

from kohakuterrarium.packages.installed.at_fault import (
    of_package,
    package_at,
    package_at_fault,
)
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.loop_steps import KT_FOLDER

name_now = deferred("kohakuterrarium.utils.former:name_now")


# Runs the imports of a file from outside, and is not what asks for them.
_IMPORTS_FOR_OTHERS = os.path.join(KT_FOLDER, "core", "config", "own_imports.py")


def absent_part(error: BaseException) -> str:
    """The module of KohakuTerrarium, or the name in one, that ``error`` did not find."""
    module = getattr(error, "name", None) or ""
    if not isinstance(error, ImportError) or not module.startswith("kohakuterrarium."):
        return ""
    if isinstance(error, ModuleNotFoundError):
        return module
    name = re.match(r"cannot import name '(\w+)' from '", str(error))
    return f"{module}.{name[1]}" if name else ""


def _importing_file(error: BaseException) -> Path | None:
    """The file whose import raised ``error``; None for one of KohakuTerrarium itself."""
    file, step = None, error.__traceback__
    while step is not None:
        name = step.tb_frame.f_code.co_filename
        is_machinery = name.startswith("<") or "importlib" in Path(name).parts
        if not is_machinery and name != _IMPORTS_FOR_OTHERS:
            file = name
        step = step.tb_next
    return Path(file) if file and not file.startswith(KT_FOLDER) else None


def for_other_version(error: BaseException, place: str = "") -> str:
    """The sentence about code that uses what this KohakuTerrarium does not have there,
    or ``""`` for any other ``error``.

    ``place`` names the code; without it that is the file with the import.
    """
    part = absent_part(error)
    if not part:
        return ""
    package = package_at_fault(error)
    if not place:
        file = _importing_file(error)
        if file is None:
            return ""
        place = file.name
        if package and package_at(file) == package:
            root = get_package_root(package)
            if root is not None and file.is_relative_to(root):
                place = file.relative_to(root).as_posix()
    now = name_now(part)
    where = "this KohakuTerrarium"
    return (
        f"{place}{of_package(package)} is written for an older KohakuTerrarium: "
        f"it uses {part}, which "
        + (f"is {now} in {where}" if now else f"{where} does not have")
    )


__all__ = ["absent_part", "for_other_version"]
