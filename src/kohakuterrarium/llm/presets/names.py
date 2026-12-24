"""The name a saved model has now, when the one it was saved under is gone."""

from kohakuterrarium.llm.presets.catalog import (
    get_all_presets,
    own_name,
    resolve_alias,
    resolve_retired,
)
from kohakuterrarium.llm.presets.store import load_presets, preset_from_data
from kohakuterrarium.llm.profiles.types import LLMPreset
from kohakuterrarium.llm.profiles.variations import (
    normalize_variation_selections,
    parse_variation_selector,
)


def options_left(options: dict[str, str], preset: LLMPreset) -> dict[str, str]:
    """Of ``options`` those that ``preset`` has; a thinking level becomes its nearest."""
    left: dict[str, str] = {}
    for group, option in options.items():
        try:
            left |= normalize_variation_selections({group: option}, preset)
        except ValueError:
            continue
    return left


def renewed(selector: str) -> str:
    """``selector``, or its successor when it names a model that is gone.

    Of the options after the name, those the successor has stay.
    """
    try:
        base, options = parse_variation_selector(selector)
    except ValueError:
        return selector
    provider, slash, name = base.partition("/")
    if not slash:
        provider, name = resolve_alias(base) or ("", base)
    if not provider or (provider, name) in load_presets():
        return selector
    if not (newer := resolve_retired(own_name(provider, name), provider)):
        return selector
    preset = preset_from_data(newer[0][1], get_all_presets()[newer[0]], provider)
    left = options_left(options, preset)
    chosen = ",".join(f"{group}={option}" for group, option in sorted(left.items()))
    return f"{provider}/{preset.name}" + (f"@{chosen}" if chosen else "")


__all__ = ["options_left", "renewed"]
