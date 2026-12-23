"""Choose the model for work that runs beside a creature.

The choice never leaves the creature's provider, so nothing it said goes to
someone who has not seen it already.
"""

import ipaddress
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.store import load_presets, preset_from_data
from kohakuterrarium.llm.profiles.resolve import load_backends
from kohakuterrarium.llm.profiles.types import LLMPreset, ModelIdentity
from kohakuterrarium.utils.env_interp import interpolate_env_vars

_REASONING_GROUPS = ("reasoning", "thinking")
# From least to most; an option with another name is never chosen.
_REASONING_ORDER = ("none", "off", "minimal", "low", "medium", "high", "xhigh", "max")
_NEAR_SUFFIXES = (".local", ".lan", ".internal", ".localhost")


@dataclass(frozen=True)
class BackgroundModel:
    """A model for a plugin's own requests; whoever asked for it closes ``llm``."""

    llm: LLMProvider
    name: str
    # The creature's own model, for want of a smaller one.
    is_own: bool
    # Whether a request beside the creature's own is fine.
    parallel: bool


def small_preset(own: ModelIdentity) -> str:
    """The small model's selector at ``own``'s provider, or ``""`` without one.

    A preset the user marked comes first. Behind a router, a marked preset of
    the catalog counts only when it is from the vendor of the creature's model.
    """
    if not own.provider:
        return ""
    saved = load_presets()
    mine = [p for p in saved.values() if p.provider == own.provider and p.background]
    vendor = _vendor(own.model or "")
    found = _of_vendor(mine, vendor) or next(iter(mine), None)
    if found is None:
        refused = {key for key, preset in saved.items() if preset.background is False}
        catalog = [
            preset_from_data(name, data, provider)
            for (provider, name), data in get_all_presets().items()
            if provider == own.provider
            and data.get("background") is True
            and (provider, name) not in refused
        ]
        found = _of_vendor(catalog, vendor)
    return f"{found.provider}/{found.name}" if found else ""


def least_reasoning(preset: LLMPreset, selections: dict[str, str]) -> dict[str, str]:
    """``selections`` with the least reasoning that ``preset`` offers."""
    chosen = dict(selections)
    for group in _REASONING_GROUPS:
        options = preset.variation_groups.get(group) or {}
        least = next((name for name in _REASONING_ORDER if name in options), None)
        if least is not None:
            chosen[group] = least
    return chosen


def runs_in_parallel(provider: str | None) -> bool:
    """Whether ``provider`` takes requests beside each other.

    A provider that does not say so does, unless its endpoint is on this
    machine or a private network. An unknown provider does not.
    """
    backend = load_backends().get(provider or "")
    if backend is None:
        return False
    if backend.parallel is not None:
        return backend.parallel
    return not _is_near(backend.base_url)


def _vendor(model: str) -> str:
    """The vendor a router's model id starts with; empty for a direct id."""
    return model.partition("/")[0] if "/" in model else ""


def _of_vendor(presets: Iterable[LLMPreset], vendor: str) -> LLMPreset | None:
    return next((p for p in presets if _vendor(p.model) == vendor), None)


def _is_near(base_url: str) -> bool:
    """Whether ``base_url`` points to this machine or a private network."""
    url = interpolate_env_vars(base_url or "").strip()
    host = (urlsplit(url if "://" in url else f"//{url}").hostname or "").lower()
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith(_NEAR_SUFFIXES)
    return address.is_private or address.is_loopback or address.is_link_local


__all__ = ["BackgroundModel", "least_reasoning", "runs_in_parallel", "small_preset"]
