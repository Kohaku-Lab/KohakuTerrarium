"""Which of the libraries that a package names this Python does not have."""

import importlib.metadata
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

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


def wanted(needs: Iterable[str]) -> Iterator[Any]:
    """The requirements among ``needs`` that hold on this computer, without what only pip
    can read, such as an address."""
    for need in needs:
        try:
            one = requirements.Requirement(need)
        except requirements.InvalidRequirement:
            continue
        if one.marker is None or one.marker.evaluate({"extra": ""}):
            yield one


def distribution_of(name: str) -> importlib.metadata.Distribution | None:
    """The library ``name`` as this Python would load it; None when it is not there."""
    try:
        return importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def accepts(need: Any, found: importlib.metadata.Distribution) -> bool:
    """Whether the requirement ``need`` is met by the version that was ``found``."""
    return need.specifier.contains(found.version, prereleases=True)


def missing_among(needs: Iterable[str]) -> list[str]:
    """The names of the ``needs`` that are not here, or in a version they do not accept.

    What only pip can read, such as an address, is not among them.
    """
    return [
        need.name
        for need in wanted(needs)
        if (found := distribution_of(need.name)) is None or not accepts(need, found)
    ]


__all__ = ["accepts", "distribution_of", "listed_in", "missing_among", "wanted"]
