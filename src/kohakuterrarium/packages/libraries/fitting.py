"""Whether this KT can have the Python libraries of a package beside its own.

Some cannot be changed for a package: all those of the app on a phone, and those that a
release of KT ships. In another environment pip may change one within the range that KT
itself works with.
"""

import importlib.metadata
from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium import __version__
from kohakuterrarium.errors import LibraryVersionError
from kohakuterrarium.packages.libraries.missing import accepts, distribution_of, wanted
from kohakuterrarium.packages.libraries.state import brings_python
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

specifiers = deferred_module("packaging.specifiers")
packaging_names = deferred_module("packaging.utils")

_RELEASE = Path(__file__).resolve().parents[3]


def check_fitting(package: str, needs: Iterable[str]) -> None:
    """Raise :class:`LibraryVersionError` when this KT can never have one of ``needs``,
    the libraries that ``package`` names (blocking)."""
    for need in wanted(needs):
        found = distribution_of(need.name)
        if found is not None and accepts(need, found):
            continue
        asks = f"{need.name}{need.specifier}"
        if is_mobile_profile():
            here = f"has {found.version}" if found is not None else "does not have it"
            raise LibraryVersionError(
                f"{package} needs {asks}, and the app {here}. An app on a phone "
                "cannot install Python libraries: update the KT app, or wait for a "
                f"version of {package} that fits. Nothing was changed."
            )
        if own := _own_range(need, found):
            raise LibraryVersionError(
                f"{package} needs {asks}, and KohakuTerrarium {__version__} works with "
                f"{need.name}{own}. Update KohakuTerrarium, or use a version of "
                f"{package} that fits. Nothing was changed."
            )


def _own_range(need, found: importlib.metadata.Distribution | None) -> str:
    """The versions that KT needs itself where ``need`` accepts none of them, or nothing."""
    shipped = found is not None and Path(found.locate_file("")).resolve() == _RELEASE
    if shipped and brings_python():
        return f"=={found.version}"
    own = own_needs().get(packaging_names.canonicalize_name(need.name))
    if own is None or meet(need.specifier, own.specifier):
        return ""
    return str(own.specifier)


def kept_ranges(needs: Iterable[str]) -> list[str]:
    """What KT needs itself of the libraries that pip will change for ``needs``, to be
    asked for together with them."""
    own = own_needs()
    return [
        f"{one.name}{one.specifier}"
        for need in wanted(needs)
        if (one := own.get(packaging_names.canonicalize_name(need.name)))
        and one.specifier
        and not ((found := distribution_of(need.name)) and accepts(need, found))
    ]


def own_needs() -> dict:
    """The libraries KT needs by name; empty where it is not installed."""
    try:
        lines = importlib.metadata.requires("kohakuterrarium") or []
    except importlib.metadata.PackageNotFoundError:
        return {}
    return {packaging_names.canonicalize_name(one.name): one for one in wanted(lines)}


def meet(one, other) -> bool:
    """Whether a version can be in both ranges: at an end of one, or right above it."""
    both = specifiers.SpecifierSet(f"{one},{other}".strip(","))
    ends = [spec.version.removesuffix(".*") for spec in both]
    tried = ["0", *ends, *(f"{end}.0.0.1" for end in ends)]
    return any(both.contains(version, prereleases=True) for version in tried)


__all__ = ["check_fitting", "kept_ranges", "meet", "own_needs"]
