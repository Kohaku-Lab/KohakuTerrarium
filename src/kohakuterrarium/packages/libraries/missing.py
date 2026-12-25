"""Which of the libraries that a package names this Python does not have."""

import importlib.metadata
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

from kohakuterrarium.utils.deferred import deferred_module

requirements = deferred_module("packaging.requirements")


def listed_in(file: Path) -> Iterator[str]:
    """The lines of a ``requirements.txt`` that ask for something; none without the file."""
    if not file.is_file():
        return
    try:
        lines = file.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeError:
        # another encoding, which pip knows
        lines = [f"-r {file}"]
    for line in lines:
        if line := re.sub(r"(^|\s)#.*", "", line).strip():
            yield line


def missing_among(needs: Iterable[str]) -> list[str]:
    """The names of the ``needs`` that are not here.

    What only pip can read, such as an address, is not among them.
    """
    found = []
    for need in needs:
        try:
            one = requirements.Requirement(need)
        except requirements.InvalidRequirement:
            continue
        if one.marker is not None and not one.marker.evaluate({"extra": ""}):
            continue
        try:
            importlib.metadata.distribution(one.name)
        except importlib.metadata.PackageNotFoundError:
            found.append(one.name)
    return found


__all__ = ["listed_in", "missing_among"]
