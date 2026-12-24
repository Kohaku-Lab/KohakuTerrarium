"""Entries of a creature config that name a module of an installed package."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any


def from_package(
    entry: Any, find: Callable[[str], tuple[str, str] | None], name: str | None = None
) -> Any:
    """Fill in the module and class that a package declares for a ``type: package`` entry."""
    if entry.type != "package" or entry.module:
        return entry
    found = find(name or entry.name or "")
    if found is None:
        return entry
    return replace(entry, module=found[0], class_name=found[1])


def io_from_package(entry: Any, find: Callable[[str], tuple[str, str] | None]) -> Any:
    """The same for an input or output, whose name stands among its options."""
    name = entry.options.get("name")
    filled = from_package(entry, find, name) if isinstance(name, str) else entry
    if filled is entry:
        return entry
    options = {key: value for key, value in entry.options.items() if key != "name"}
    return replace(filled, options=options)
