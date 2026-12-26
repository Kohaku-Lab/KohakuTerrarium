"""Libraries that an earlier KT brought and nothing in this environment needs any more.

An update by pip takes a library back into the range KT works with, and leaves what the
version of before had brought. Nothing is removed here: :func:`left_behind` tells.
"""

import importlib.metadata
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.packages.libraries.fitting import meet, own_needs
from kohakuterrarium.packages.libraries.missing import accepts, wanted
from kohakuterrarium.packages.libraries.restore import declared
from kohakuterrarium.packages.libraries.state import brings_python
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.manifest import own_index
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

client = deferred("kohakuterrarium.utils.outside.clients:client")
requirements = deferred_module("packaging.requirements")
packaging_names = deferred_module("packaging.utils")

logger = get_logger(__name__)

_ABOUT = "https://pypi.org/pypi/{name}/{version}/json"
_SECONDS = 8.0
_INSTALLERS = ("pip", "setuptools", "wheel", "uv")

Library = importlib.metadata.Distribution


@dataclass(frozen=True)
class LeftBehind:
    """The libraries by name, and the bytes of their files."""

    names: tuple[str, ...]
    size: int


def _asked_index(name: str, version: str) -> list[str]:
    """What ``version`` of ``name`` needs, as the index knows it; empty when nobody told."""
    if own_index():
        return []
    try:
        with client(timeout=_SECONDS) as asking:
            said = asking.get(_ABOUT.format(name=name, version=version))
            return said.raise_for_status().json()["info"]["requires_dist"] or []
    except Exception as error:  # What is here tells the rest.
        logger.debug("the index did not tell what a library needs", error=str(error))
        return []


def left_behind(
    needs_of: Callable[[str, str], list[str]] = _asked_index,
) -> LeftBehind | None:
    """What is left of an earlier KT, None when nothing is (blocking).

    It starts from libraries that want a version of another that KT's own range excludes:
    what that version needed, as ``needs_of`` tells, was brought by it. When anything
    else wants that version too, nothing is left behind. A library that the user asked
    pip for, that a package of KT names or that another library needs is never among
    them; uv does not write down who asked.
    """
    if brings_python() or is_mobile_profile():
        return None
    installed = _installed()
    kept = _reached(installed, _roots(installed))
    left = set()
    for wanting, versions in _clashing(installed, kept).values():
        lines = [line for one in sorted(versions) for line in needs_of(*one)]
        brought = {_canonical(need.name) for need in wanted(lines)}
        found = _free(installed, kept, brought)
        if wanting <= found:
            left |= found
    if not left:
        return None
    size = sum(file.size or 0 for name in left for file in installed[name].files or ())
    return LeftBehind(tuple(sorted(left)), size)


def _free(installed: dict[str, Library], kept: set[str], names: set[str]) -> set[str]:
    """``names`` and what they need, without what anything beyond them needs."""
    free = _reached(installed, ((name, ()) for name in names)) - kept
    while held := free & _held_by_others(installed, kept | free):
        free -= held
    return free


def _canonical(name: str) -> str:
    return packaging_names.canonicalize_name(name)


def _installed() -> dict[str, Library]:
    found: dict[str, Library] = {}
    for library in importlib.metadata.distributions():
        if name := library.metadata["Name"]:
            found.setdefault(_canonical(name), library)
    return found


def _extras(library: Library) -> tuple[str, ...]:
    return tuple(library.metadata.get_all("Provides-Extra") or ())


def _needs(library: Library, extras: Iterable[str]) -> Iterator[Any]:
    """What ``library`` needs on this computer, with what its ``extras`` add."""
    for line in library.requires or ():
        try:
            need = requirements.Requirement(line)
        except requirements.InvalidRequirement:
            continue
        marker = need.marker
        if not marker or any(marker.evaluate({"extra": e}) for e in ("", *extras)):
            yield need


def _roots(installed: dict[str, Library]) -> Iterator[tuple[str, tuple[str, ...]]]:
    """What is wanted for itself, with its extras."""
    for name in _INSTALLERS:
        yield name, ()
    for package in list_packages():
        if root := get_package_root(package["name"]):
            for need in wanted(declared(root)):
                yield _canonical(need.name), tuple(need.extras)
    for name, library in installed.items():
        # uv writes the file for whatever it installs.
        by_pip = (library.read_text("INSTALLER") or "").strip() == "pip"
        asked_for = by_pip and library.read_text("REQUESTED") is not None
        if asked_for or name == "kohakuterrarium":
            yield name, _extras(library)


def _reached(
    installed: dict[str, Library], roots: Iterable[tuple[str, Iterable[str]]]
) -> set[str]:
    """The installed libraries among ``roots`` and all that they need."""
    waiting = [(name, tuple(sorted(extras))) for name, extras in roots]
    seen = set()
    while waiting:
        one = name, extras = waiting.pop()
        if one in seen or name not in installed:
            continue
        seen.add(one)
        waiting += [
            (_canonical(need.name), tuple(sorted(need.extras)))
            for need in _needs(installed[name], extras)
        ]
    return {name for name, _extras in seen}


def _clashing(
    installed: dict[str, Library], kept: set[str]
) -> dict[str, tuple[set[str], set[tuple[str, str]]]]:
    """By each library of which KT's own range rules out what others here want: those
    others, and the exact versions they name."""
    own = own_needs()
    found: dict[str, tuple[set[str], set[tuple[str, str]]]] = {}
    for name, library in installed.items():
        for need in _needs(library, ()) if name not in kept else ():
            asked = _canonical(need.name)
            here = installed.get(asked)
            if (
                here is not None
                and asked in own
                and not accepts(need, here)
                and not meet(need.specifier, own[asked].specifier)
            ):
                wanting, versions = found.setdefault(asked, (set(), set()))
                wanting.add(name)
                versions |= {
                    (asked, spec.version)
                    for spec in need.specifier
                    if spec.operator == "==" and not spec.version.endswith(".*")
                }
    return found


def _held_by_others(installed: dict[str, Library], known: set[str]) -> set[str]:
    """What the libraries beyond ``known`` need, any extra of theirs included."""
    return {
        _canonical(need.name)
        for name, library in installed.items()
        if name not in known
        for need in _needs(library, _extras(library))
    }


__all__ = ["LeftBehind", "left_behind"]
