"""Which libraries of a package an update brings to the newest version it accepts."""

from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.packages.libraries.fitting import own_needs
from kohakuterrarium.packages.libraries.missing import (
    distribution_of,
    listed_in,
    wanted,
)
from kohakuterrarium.utils.deferred import deferred_module

packaging_names = deferred_module("packaging.utils")


def may_be_newer(declared: Iterable[str], listed: Path) -> dict[str, str]:
    """The requirements among ``declared`` and those of the file ``listed`` that may be
    met by a newer version, each with the version that is here.

    Without the libraries KohakuTerrarium needs itself, and without a file that gives
    options to pip, such as another index.
    """
    lines = list(listed_in(listed))
    if any(line.startswith("-") for line in lines):
        lines = []
    own, found = own_needs(), {}
    for need in wanted([*map(str, declared), *lines]):
        here = distribution_of(need.name)
        if here is None or need.url:
            continue
        if packaging_names.canonicalize_name(need.name) not in own:
            found[f"{need.name}{_extras(need)}{need.specifier}"] = here.version
    return found


def own_limits() -> list[str]:
    """The ranges that KohakuTerrarium needs itself, as constraints for pip."""
    return [f"{one.name}{one.specifier}" for one in own_needs().values()]


def _extras(need) -> str:
    return f"[{','.join(sorted(need.extras))}]" if need.extras else ""


__all__ = ["may_be_newer", "own_limits"]
