"""Lays what a creature's config writes, and what the user picked, over a model.

The more special word wins: an option the user picked, then the config, then what
the model's selector or preset brings along.
"""

from collections.abc import Iterable
from copy import deepcopy
from typing import Any

from kohakuterrarium.llm.presets.groups import (
    NOT_THINKING,
    REASONING_GROUPS,
    REASONING_ORDER,
)
from kohakuterrarium.llm.profiles.types import LLMPreset, LLMProfile
from kohakuterrarium.llm.profiles.variations import (
    CONTEXT_SELECTION_KEY,
    _selection_patch,
    apply_patch_map,
    deep_merge_dicts,
    normalize_variation_selections,
)

# Config key -> profile field.
_FIELDS = {
    "temperature": "temperature",
    "reasoning_effort": "reasoning_effort",
    "service_tier": "service_tier",
    "max_tokens": "max_output",
    "retry_policy": "retry_policy",
    "extra_body": "extra_body",
}
STATED_KEYS = frozenset(_FIELDS)
_ABSENT = object()


def stated_fields(config: dict[str, Any], backend_type: str) -> dict[str, Any]:
    """The profile fields that a creature's config writes.

    A model of an OpenAI endpoint has its service tier in the request body, where
    its own options put it too.
    """
    stated = {
        name: deepcopy(config[key])
        for key, name in _FIELDS.items()
        if config.get(key) is not None
    }
    if backend_type == "openai" and "service_tier" in stated:
        stated["extra_body"] = body_with_tier(
            stated.get("extra_body"), stated.pop("service_tier")
        )
    return stated


def body_with_tier(
    extra_body: dict[str, Any] | None, service_tier: str | None
) -> dict[str, Any]:
    """``extra_body`` with the service tier, unless it names one itself."""
    return (
        {"service_tier": service_tier} | (extra_body or {})
        if service_tier
        else dict(extra_body or {})
    )


def offered_selections(
    stated: dict[str, str], picked: dict[str, str], preset: LLMPreset
) -> dict[str, str]:
    """``picked``, and those of the config's own options that ``preset`` has too."""
    chosen = normalize_variation_selections(picked, preset)
    for group, option in stated.items():
        try:
            own = normalize_variation_selections({group: option}, preset)
        except ValueError:
            continue
        chosen = own | chosen
    return chosen


def offered_effort(effort: str, preset: LLMPreset) -> tuple[str, str] | None:
    """The group and option of ``preset`` for a written ``reasoning_effort``.

    That level, else the nearest lower one, else the lowest there is. None when the
    model offers no level, or the word is none.
    """
    level = effort.strip().lower()
    for group in REASONING_GROUPS:
        options = (preset.variation_groups or {}).get(group)
        if not options:
            continue
        try:
            exact = normalize_variation_selections({group: level}, preset)
        except ValueError:
            exact = {}
        if exact:
            return group, exact[group]
        found = _nearest_level(level, options)
        return (group, found) if found else None
    return None


def _nearest_level(level: str, options: Iterable[str]) -> str:
    if level not in REASONING_ORDER:
        return ""
    offered = [one for one in REASONING_ORDER if one in options]
    still = [one for one in offered if one in NOT_THINKING]
    thinking = [one for one in offered if one not in NOT_THINKING]
    if level in NOT_THINKING:
        return (still or thinking or [""])[0]
    rank = REASONING_ORDER.index(level)
    lower = [one for one in thinking if REASONING_ORDER.index(one) < rank]
    return (lower[-1:] or thinking[:1] or [""])[0]


def lay_over(
    profile: LLMProfile,
    preset: LLMPreset | None,
    stated: dict[str, Any],
    picked: dict[str, str],
) -> None:
    """Put ``stated`` over ``profile``, and the options ``picked`` over both."""
    values = {name: getattr(profile, name) for name in _FIELDS.values()}
    body = deep_merge_dicts(values["extra_body"] or {}, stated.get("extra_body") or {})
    values |= stated | {"extra_body": body}
    chosen: dict[str, str] = {}
    if preset is not None:
        chosen = normalize_variation_selections(picked, preset)
        for group, option in chosen.items():
            patch = _selection_patch(preset.variation_groups, group, option)
            own = {path: v for path, v in patch.items() if _root(path) in values}
            values = apply_patch_map(values, own)
    for name, value in values.items():
        setattr(profile, name, value)
    if preset is not None:
        _name_options(profile, preset, stated, values, chosen)


def _name_options(
    profile: LLMProfile,
    preset: LLMPreset,
    stated: dict[str, Any],
    values: dict[str, Any],
    picked: dict[str, str],
) -> None:
    """Have the profile name the options that the stated values amount to."""
    named = dict(profile.selected_variations)
    for group, options in (preset.variation_groups or {}).items():
        paths = {path for patch in options.values() for path in patch or {}}
        if (
            group in picked
            or group == CONTEXT_SELECTION_KEY
            or all(_at(stated, path) is _ABSENT for path in paths)
        ):
            continue
        fitting = [
            name
            for name, patch in options.items()
            if patch and all(_at(values, path) == v for path, v in patch.items())
        ]
        if named.get(group) in fitting:
            continue
        named.pop(group, None)
        if fitting:
            named[group] = max(fitting, key=lambda name: len(options[name]))
    profile.selected_variations = named


def _root(path: str) -> str:
    return path.split(".", 1)[0]


def _at(tree: dict[str, Any], path: str) -> Any:
    found: Any = tree
    for part in path.split("."):
        if not isinstance(found, dict) or part not in found:
            return _ABSENT
        found = found[part]
    return found


__all__ = [
    "STATED_KEYS",
    "body_with_tier",
    "lay_over",
    "offered_effort",
    "offered_selections",
    "stated_fields",
]
