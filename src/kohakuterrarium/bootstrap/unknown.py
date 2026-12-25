"""What to say of a tool or plugin that a config names and nobody has."""

import inspect
from collections.abc import Iterable, Mapping
from typing import Any

from kohakuterrarium.builtins.plugin_catalog import list_catalog_plugins
from kohakuterrarium.builtins.tool_catalog import list_builtin_tools
from kohakuterrarium.core.config.check.wording import did_you_mean
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.packages.resolve import declared_by, declared_names
from kohakuterrarium.packages.walk import is_gone
from kohakuterrarium.utils.near_words import close_to

TOOL_TYPES = "builtin, package, custom, trigger"
_HOOK_PREFIXES = ("pre_", "post_")


def _unfinished(kind: str, name: str) -> str:
    """The sentence about a package that lists ``name`` but not where it is."""
    package, entry = declared_by(f"{kind}s", name) or ("", {})
    return unfinished_entry(package, kind, entry) if package else ""


def unfinished_entry(package: str, kind: str, entry: dict[str, Any]) -> str:
    """The same about one ``entry`` of a manifest, or an empty text."""
    missing = [
        f"`{key}`"
        for key, given in (
            ("module", entry.get("module")),
            ("class", entry.get("class") or entry.get("class_name")),
        )
        if not given
    ]
    if not missing:
        return ""
    return (
        f"The package '{package}' lists the {kind} '{entry.get('name')}' without "
        f"{', '.join(missing)}"
    )


def no_package_subagent(name: str) -> str:
    """Why an entry with ``type: package`` finds no sub-agent."""
    return (
        f"No installed package has a sub-agent '{name}'"
        f"{did_you_mean(name, declared_names('subagents'))}"
    )


def no_package_skill(name: str, known: Iterable[str]) -> str:
    """Why a name under ``skills:`` turns nothing on."""
    return f"No installed package has a skill '{name}'{did_you_mean(name, known)}"


def no_package_tool(name: str) -> str:
    """Why an entry with ``type: package`` finds no tool."""
    return _unfinished("tool", name) or (
        f"No installed package has a tool '{name}'"
        f"{did_you_mean(name, declared_names('tools'))}"
    )


def no_builtin_tool(name: str) -> str:
    """Why an entry without a type finds no tool."""
    said = f"Unknown built-in tool: '{name}'"
    if found := declared_by("tools", name):
        return (
            f"{said}; the package '{found[0]}' has one of that name: add "
            "`type: package` to the entry"
        )
    return f"{said}{did_you_mean(name, list_builtin_tools())}"


def no_plugin(name: str) -> str:
    """Why an entry that is only a name finds no plugin."""
    known = [spec["name"] for spec in list_catalog_plugins()]
    return _unfinished("plugin", name) or (
        f"Plugin '{name}' not found in the builtin catalog or any installed package"
        f"{did_you_mean(name, [*known, *declared_names('plugins')])}"
    )


def gone_plugin(name: str, module: str) -> str:
    """What to say of an entry whose package does not have the plugin any more."""
    package, entry = declared_by("plugins", name) or ("", {})
    if not is_gone(entry) or (module and module != entry.get("module")):
        return ""
    said = (
        f"The package '{package}' has no plugin '{name}' any more, so this entry does "
        "nothing"
    )
    if other := entry.get("replaced_by"):
        return f"{said}. Use '{other}' in its place"
    about = str(entry.get("description") or "").strip()
    return f"{said}. {about}" if about else said


def misnamed_hooks(plugin: Any) -> list[str]:
    """A sentence for each method of ``plugin`` that looks like a hook and is none."""
    known = [
        name
        for name, value in vars(BasePlugin).items()
        if callable(value) and not name.startswith("_")
    ]
    said = []
    for name, value in vars(type(plugin)).items():
        if name.startswith("_") or not callable(value) or hasattr(BasePlugin, name):
            continue
        meant = close_to(name, known)
        if meant or name.startswith(_HOOK_PREFIXES):
            said.append(
                f"The plugin '{plugin.name}' has a method `{name}`, which is not a hook of "
                f"KT{did_you_mean(name, known)}"
            )
    return said


def unknown_options(plugin: BasePlugin, options: Mapping[str, Any]) -> list[str]:
    """A sentence for each option that ``plugin`` took without having it.

    A plugin of somebody else that declares no options is believed to know its own.
    """
    schema = type(plugin).option_schema() or {}
    if not schema and not type(plugin).__module__.startswith("kohakuterrarium."):
        return []
    named = (
        name
        for name, given in inspect.signature(type(plugin)).parameters.items()
        if given.kind is not given.VAR_KEYWORD
    )
    known = {*schema, *named}
    return [
        f"The plugin '{plugin.name}' has no option `{name}`; it changes nothing"
        f"{did_you_mean(name, sorted(schema))}"
        for name, value in options.items()
        if name not in known and plugin.current_options({name: value}) == {name: value}
    ]
