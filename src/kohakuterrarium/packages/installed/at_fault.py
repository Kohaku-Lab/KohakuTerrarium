"""Which installed package a part, a fault or a sentence about one belongs to."""

import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.packages.locations import is_local_project
from kohakuterrarium.packages.resolve import package_ref
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.loop_steps import module_of

_NAMED = re.compile(
    r" of the package ([\w.-]+) (\S+?)(?=\. | is written for an older )"
)


def package_at(folder: Path) -> str:
    """The installed package that ``folder`` or a file is in, ``""`` outside of them."""
    ref = package_ref(folder)
    return ref[1:].split("/", 1)[0] if ref else ""


def package_of(about: Any) -> str:
    """The installed package with its version that a tool, a plugin or another part is
    from, or ``""``."""
    file = getattr(sys.modules.get(module_of(about)), "__file__", None)
    return package_among([file]) if file else ""


def package_among(files: Iterable[str]) -> str:
    """The first installed package with its version that one of ``files`` is in, or ``""``."""
    for file in files:
        name = package_at(Path(file)) if Path(file).is_absolute() else ""
        if name and not is_local_project(name):
            return _with_version(name)
    return ""


def package_at_fault(error: BaseException) -> str:
    """The package whose code raised ``error`` last, or ``""``."""
    name, step = "", error.__traceback__
    while step is not None:
        file = Path(step.tb_frame.f_code.co_filename)
        if file.is_absolute():
            name = package_at(file) or name
        step = step.tb_next
    return name


def _with_version(name: str) -> str:
    version = next((p["version"] for p in list_packages() if p["name"] == name), "?")
    return f"{name} {version}"


def of_package(name: str) -> str:
    """What follows a part in a sentence: its package with the version, or nothing."""
    return "" if is_local_project(name) else f" of the package {_with_version(name)}"


def with_package(error: BaseException, text: str) -> str:
    """``text`` of ``error``, with the package before it whose code raised it."""
    name = package_at_fault(error)
    if not name or is_local_project(name) or package_in(text):
        return text
    return f"{_with_version(name)}: {text}"


def package_in(sentence: str) -> str:
    """The package that :func:`of_package` named in ``sentence``, or ``""``."""
    found = _NAMED.search(sentence)
    return found[1] if found else ""


__all__ = [
    "of_package",
    "package_among",
    "package_at",
    "package_at_fault",
    "package_in",
    "package_of",
    "with_package",
]
