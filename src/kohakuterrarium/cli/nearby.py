"""The installed creatures and terrariums that a name somebody typed may mean."""

import sys
from difflib import get_close_matches

from kohakuterrarium.cli.words import say
from kohakuterrarium.studio.catalog.packages.packages import list_installed_packages


def refs_of(package: dict) -> dict[str, str]:
    """``@package/…`` of each creature and terrarium of an installed package, by name."""
    refs = {}
    for kind in ("creatures", "terrariums"):
        for entry in package.get(kind) or []:
            path = entry.get("path") or f"{kind}/{entry['name']}"
            refs[entry["name"]] = f"@{package['name']}/{path}"
    return refs


def meant(ref: str) -> list[str]:
    """The refs whose name is like the last part of ``ref``, the closest first; all of
    a package for its own name."""
    named: dict[str, list[str]] = {}
    for package in list_installed_packages():
        if ref.strip("@/") == package["name"]:
            return [*refs_of(package).values()]
        for name, there in refs_of(package).items():
            named.setdefault(name, []).append(there)
    last = ref.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return [r for name in get_close_matches(last, named, n=2) for r in named[name]]


def tell_meant(ref: str, command: str) -> None:
    """Say what to type instead of ``ref``, when something installed is called like it."""
    for there in meant(ref):
        meant_so = say("Perhaps you meant: {command}", command=f"{command} {there}")
        print(meant_so, file=sys.stderr)


__all__ = ["meant", "refs_of", "tell_meant"]
