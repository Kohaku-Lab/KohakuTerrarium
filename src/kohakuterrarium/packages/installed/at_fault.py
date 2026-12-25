"""The package that a sentence about a part for an older KohakuTerrarium names."""

import re
from pathlib import Path

from kohakuterrarium.packages.locations import is_local_project
from kohakuterrarium.packages.resolve import package_ref
from kohakuterrarium.packages.walk import list_packages

_NAMED = re.compile(
    r" of the package ([\w.-]+) (\S+?)(?=\. | is written for an older )"
)


def package_at(folder: Path) -> str:
    """The installed package that ``folder`` or a file is in, ``""`` outside of them."""
    ref = package_ref(folder)
    return ref[1:].split("/", 1)[0] if ref else ""


def package_at_fault(error: BaseException) -> str:
    """The package whose code raised ``error`` last, or ``""``."""
    name, step = "", error.__traceback__
    while step is not None:
        file = Path(step.tb_frame.f_code.co_filename)
        if file.is_absolute():
            name = package_at(file) or name
        step = step.tb_next
    return name


def of_package(name: str) -> str:
    """What follows a part in a sentence: its package with the version, or nothing."""
    if is_local_project(name):
        return ""
    version = next((p["version"] for p in list_packages() if p["name"] == name), "?")
    return f" of the package {name} {version}"


def package_in(sentence: str) -> str:
    """The package that :func:`of_package` named in ``sentence``, or ``""``."""
    found = _NAMED.search(sentence)
    return found[1] if found else ""


__all__ = ["of_package", "package_at", "package_at_fault", "package_in"]
