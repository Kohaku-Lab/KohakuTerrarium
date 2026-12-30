"""Choose the model for work that runs beside a creature.

The choice never leaves the creature's provider, so nothing it said goes to
someone who has not seen it already.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.endpoint import is_near
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.drafts import usual_effort
from kohakuterrarium.llm.presets.store import (
    load_presets,
    preset_from_data,
    shipped_preset,
)
from kohakuterrarium.llm.profiles.efforts import REASONING_GROUPS, REASONING_ORDER
from kohakuterrarium.llm.profiles.resolve import load_backends
from kohakuterrarium.llm.profiles.types import LLMPreset, ModelIdentity
from kohakuterrarium.utils.env_interp import interpolate_env_vars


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
    found = _small(own)
    return f"{found.provider}/{found.name}" if found else ""


def small_model(own: ModelIdentity) -> str:
    """Like :func:`small_preset`, with the least reasoning that it offers.

    A model that the user marked, or whose effort they changed, is as they have it.
    """
    found = _small(own)
    if found is None:
        return ""
    shipped = shipped_preset(found.provider, found.name)
    if (
        shipped is None
        or not shipped.background
        or usual_effort(found) != usual_effort(shipped)
    ):
        return f"{found.provider}/{found.name}"
    return selector_with(found, least_reasoning(found, {}))


def selector_with(preset: LLMPreset, selections: dict[str, str]) -> str:
    """How ``preset`` is asked for with ``selections`` of its options."""
    options = ",".join(f"{group}={name}" for group, name in selections.items())
    return f"{preset.provider}/{preset.name}" + (f"@{options}" if options else "")


def _small(own: ModelIdentity) -> LLMPreset | None:
    if not own.provider:
        return None
    saved = load_presets()
    mine = [p for p in saved.values() if p.provider == own.provider and p.background]
    vendor = _vendor(own.model or "")
    found = _of_vendor(mine, vendor) or next(iter(mine), None)
    if found is None:
        refused = {key for key, preset in saved.items() if preset.background is False}
        catalog = [
            saved.get((provider, name)) or preset_from_data(name, data, provider)
            for (provider, name), data in get_all_presets().items()
            if provider == own.provider
            and data.get("background") is True
            and (provider, name) not in refused
        ]
        found = _of_vendor(catalog, vendor)
    return found


def least_reasoning(preset: LLMPreset, selections: dict[str, str]) -> dict[str, str]:
    """``selections`` with the least reasoning that ``preset`` offers."""
    chosen = dict(selections)
    for group in REASONING_GROUPS:
        options = preset.variation_groups.get(group) or {}
        least = next((name for name in REASONING_ORDER if name in options), None)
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
    return not is_near(interpolate_env_vars(backend.base_url or ""))


def _vendor(model: str) -> str:
    """The vendor a router's model id starts with; empty for a direct id."""
    return model.partition("/")[0] if "/" in model else ""


def _of_vendor(presets: Iterable[LLMPreset], vendor: str) -> LLMPreset | None:
    return next((p for p in presets if _vendor(p.model) == vendor), None)


__all__ = [
    "BackgroundModel",
    "least_reasoning",
    "runs_in_parallel",
    "selector_with",
    "small_model",
    "small_preset",
]
