"""The models that KT and the installed packages ship, by provider and name."""

from typing import Any

from kohakuterrarium.llm.presets.aliases import (
    ALIASES,
    own_name,
    resolve_alias,
    resolve_retired,
)
from kohakuterrarium.llm.presets.packages import merge_package_presets
from kohakuterrarium.llm.presets.shipped.build import SUCCESSOR
from kohakuterrarium.llm.presets.shipped.shelf import PRESETS, is_offered, recommended
from kohakuterrarium.packages.walk import list_packages, packages_fingerprint
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How many models of a provider a list shows before "more".
FRONT = 5

_all_presets_cache: dict[tuple[str, str], dict[str, Any]] | None = None
# The installed-package set the cache was built from.
_all_presets_key: tuple | None = None


def _installed_packages() -> list[dict[str, Any]]:
    """Installed package records; a failing scan yields none."""
    try:
        return list_packages()
    except Exception as e:
        logger.warning("Failed to load package presets", error=str(e), exc_info=True)
        return []


def get_all_presets() -> dict[tuple[str, str], dict[str, Any]]:
    """Built-in and package presets keyed by provider and name.

    Cached until the installed-package set changes.
    """
    global _all_presets_cache, _all_presets_key
    key = packages_fingerprint()
    if _all_presets_cache is not None and key == _all_presets_key:
        return _all_presets_cache
    packages = _installed_packages()
    _all_presets_cache = {**PRESETS, **merge_package_presets(packages, set(PRESETS))}
    _all_presets_key = key
    return _all_presets_cache


def iter_all_presets() -> list[tuple[str, str, dict[str, Any]]]:
    """Every built-in and package preset as ``(provider, name, data)``."""
    return [(p, n, d) for (p, n), d in get_all_presets().items()]


def front_presets() -> set[tuple[str, str]]:
    """The first models of each provider: what somebody who chooses sees at once."""
    front: dict[str, list[tuple[str, str]]] = {}
    for key, data in get_all_presets().items():
        first = front.setdefault(key[0], [])
        if is_offered(data) and len(first) < FRONT:
            first.append(key)
    return {key for first in front.values() for key in first}


def successor_of(provider: str, name: str) -> str:
    """The model that came after a kept one, as ``provider/name``, or ``""``."""
    newer = get_all_presets().get((provider, name), {}).get(SUCCESSOR)
    return f"{provider}/{newer}" if newer else ""


__all__ = [
    "ALIASES",
    "FRONT",
    "PRESETS",
    "front_presets",
    "get_all_presets",
    "is_offered",
    "iter_all_presets",
    "own_name",
    "recommended",
    "resolve_alias",
    "resolve_retired",
    "successor_of",
]
