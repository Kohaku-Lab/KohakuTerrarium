"""What is said of a plugin that its package does not have any more."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.packages.resolve import declared_by
from kohakuterrarium.packages.walk import is_gone, list_packages
from kohakuterrarium.utils.wording.language import other_languages


def _about(entry: Mapping[str, Any]) -> str:
    return str(entry.get("description") or "").strip()


def gone_plugin(name: str, module: str = "") -> str:
    """What to say of a config entry that names such a plugin, else an empty text."""
    package, entry = declared_by("plugins", name) or ("", {})
    if not is_gone(entry) or (module and module != entry.get("module")):
        return ""
    said = (
        f"The package '{package}' has no plugin '{name}' any more, so this entry does "
        "nothing"
    )
    if other := entry.get("replaced_by"):
        return f"{said}. Use '{other}' in its place"
    about = _about(entry)
    return f"{said}. {about}" if about else said


def _set_now(place: str, value: Any) -> str:
    """How a config sets ``value`` at ``place`` in the plugin that has the limit now."""
    plugin, _, option = place.partition(".")
    option, _, step = option.partition(".")
    written = f"{{{step}: {value}}}" if step else value
    return f"Set it in the plugin '{plugin}': `{option}: {written}`"


def lost_limits(name: str, options: Any) -> dict[str, str]:
    """A sentence for each limit that ``options`` set at such a plugin, and where it is now.

    Its entry names under ``limits`` the options that held a creature back, each with the
    ``plugin.option`` or ``plugin.option.step`` that does so today, or nothing. For KT 2
    the options of some plugins had to stand under one more ``options``.
    """
    package, entry = declared_by("plugins", name) or ("", {})
    if not is_gone(entry) or not isinstance(options, Mapping):
        return {}
    if isinstance(inner := options.get("options"), Mapping):
        options = {**inner, **options}
    lost = {}
    for key, place in (entry.get("limits") or {}).items():
        if not (value := options.get(key)):
            continue
        note = (
            f"The limit `{key}: {value}` does not hold any more: the package "
            f"'{package}' has no plugin '{name}' now"
        )
        what_now = _set_now(place, value) if place else _about(entry)
        lost[f"{note}. {what_now}" if what_now else note] = place or ""
    return lost


def about_gone(text: str, language: str) -> str:
    """``text``, the description of such a plugin, as its package says it in ``language``."""
    for package in list_packages():
        for entry in package.get("plugins") or ():
            if is_gone(entry) and _about(entry) == text:
                return other_languages(entry).get(language, text)
    return text


__all__ = ["about_gone", "gone_plugin", "lost_limits"]
