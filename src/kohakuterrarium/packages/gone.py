"""What is said of a plugin that its package does not have any more."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.packages.resolve import declared_by
from kohakuterrarium.packages.walk import is_gone, list_packages
from kohakuterrarium.utils.wording.language import other_languages

# The share of a limit at which the user is reminded, where the plugin named none.
_REMIND_AT = 0.8


def _about(entry: Mapping[str, Any]) -> str:
    return str(entry.get("description") or "").strip()


def _gone(name: str, module: str = "") -> tuple[str, Mapping[str, Any]]:
    """The package and the entry of such a plugin, by its name or by its ``module``."""
    package, entry = declared_by("plugins", name) or ("", {})
    if is_gone(entry) and module in ("", entry.get("module")):
        return package, entry
    for one in list_packages() if module else ():
        for entry in one.get("plugins") or ():
            if is_gone(entry) and entry.get("module") == module:
                return one.get("name", ""), entry
    return "", {}


def gone_plugin(name: str, module: str = "") -> str:
    """What to say of a config entry that names such a plugin, else an empty text."""
    package, entry = _gone(name, module)
    if not entry:
        return ""
    said = (
        f"The package '{package}' has no plugin '{name}' any more, so this entry does "
        "nothing"
    )
    if other := entry.get("replaced_by"):
        return f"{said}. Use '{other}' in its place"
    about = _about(entry)
    return f"{said}. {about}" if about else said


@dataclass(frozen=True)
class LostLimit:
    """A limit that was set at such a plugin, and what does the same today."""

    # What is said while nothing holds it, and once it is held at its new place.
    lost: str
    held: str
    # The plugin and its option that hold it now, empty for none, and the value there.
    plugin: str = ""
    option: str = ""
    step: str = ""
    value: Any = None


def lost_limits(name: str, options: Any, module: str = "") -> list[LostLimit]:
    """The limits that ``options`` set at such a plugin.

    Its entry names under ``limits`` the options that held a creature back, each with the
    ``plugin.option`` or ``plugin.option.step`` that does so today, or nothing. Under
    ``limit_options`` it names those that said from which share on the user was reminded
    (``soft``), and whether the limit stopped anything at all (``stops``).
    """
    package, entry = _gone(name, module)
    options = flat_options(options)
    lost = []
    for key, place in (entry.get("limits") or {}).items():
        value = options.get(key)
        if not value or (isinstance(value, (int, float)) and value < 0):
            continue
        note = (
            f"The limit `{key}: {value}` does not hold any more: the package "
            f"'{package}' has no plugin '{name}' now"
        )
        if not place:
            about = _about(entry)
            lost.append(LostLimit(f"{note}. {about}" if about else note, ""))
            continue
        plugin, _, option = place.partition(".")
        option, _, step = option.partition(".")
        now = _in_steps(value, step, options, entry.get("limit_options") or {})
        written = f"`{option}: {_written(now)}`"
        held = (
            f"The limit `{key}: {value}` of the plugin '{name}' is held by the plugin "
            f"'{plugin}' now: {written}. Write that in its place, for the package "
            f"'{package}' has no '{name}' any more"
        )
        note = f"{note}. Set it in the plugin '{plugin}': {written}"
        lost.append(LostLimit(note, held, plugin, option, step, now))
    return lost


def flat_options(options: Any) -> dict[str, Any]:
    """The options of an entry; for KT 2 those of some plugins stood under one more
    ``options``."""
    if not isinstance(options, Mapping):
        return {}
    inner = options.get("options")
    return {**(inner if isinstance(inner, Mapping) else {}), **options}


def _in_steps(
    value: Any, step: str, options: Mapping[str, Any], names: Mapping[str, str]
) -> Any:
    """``value`` as an option with steps takes it, reminding at the share it had before."""
    if step != "hard" or not isinstance(value, (int, float)):
        return {step: value} if step else value
    share = options.get(names.get("soft", ""), _REMIND_AT)
    reminds = isinstance(share, (int, float)) and 0 < share < 1
    soft = {"soft": round(value * share, 6)} if reminds else {}
    if options.get(names.get("stops", ""), True) is False:
        return soft or {"soft": value}
    return {**soft, "hard": value}


def _written(value: Any) -> str:
    """``value`` as a config has it."""
    if not isinstance(value, Mapping):
        return str(value)
    return "{" + ", ".join(f"{step}: {one}" for step, one in value.items()) + "}"


def about_gone(text: str, language: str) -> str:
    """``text``, the description of such a plugin, as its package says it in ``language``."""
    for package in list_packages():
        for entry in package.get("plugins") or ():
            if is_gone(entry) and _about(entry) == text:
                return other_languages(entry).get(language, text)
    return text


__all__ = ["LostLimit", "about_gone", "flat_options", "gone_plugin", "lost_limits"]
