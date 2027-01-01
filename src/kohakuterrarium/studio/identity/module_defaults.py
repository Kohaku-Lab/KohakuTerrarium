"""Tool and plugin defaults used to initialize new Studio sessions."""

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.tool_catalog import list_configurable_tools
from kohakuterrarium.core.tools.native_validation import validate_native_tool_options
from kohakuterrarium.modules.plugin.option_validation import validate_plugin_options
from kohakuterrarium.modules.tool.runtime_options import validate_tool_options
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_all, write_atomic
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.modules.plugin.manager.manager import PluginManager

init_plugins = deferred("kohakuterrarium.bootstrap.plugins:init_plugins")

logger = get_logger(__name__)


def defaults_path() -> Path:
    """Return the server's new-session module defaults file."""
    return config_dir() / "module-defaults.json"


def load_defaults(*, watched: bool = False) -> dict[str, Any]:
    """Read explicitly saved defaults; a missing file means no overrides.

    ``watched`` says that a person sees the session and can answer it. Entries
    marked ``watched_only`` are left out for any other session, and nothing is
    left of a kind without entries.
    """
    path = defaults_path()
    if not path.exists():
        return {}
    data = json.loads(read_all(path, encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Module defaults must be an object")
    if watched:
        return data
    unwatched = {
        kind: {
            name: entry
            for name, entry in entries.items()
            if not entry.get("watched_only")
        }
        for kind, entries in data.items()
    }
    return {kind: entries for kind, entries in unwatched.items() if entries}


def module_catalog(plugins: "PluginManager | None" = None) -> list[dict]:
    """List configurable tools and discovered plugins without starting an agent."""
    modules = [_without_own_places(module) for module in list_configurable_tools()]
    for plugin in (plugins or init_plugins([])).list_plugins_with_options():
        modules.append({"type": "plugin", **plugin})
    return modules


def _without_own_places(module: dict) -> dict:
    """``module`` without the options whose default is set on another page."""
    schema = {k: v for k, v in module["schema"].items() if not v.get("default_in")}
    return module | {
        "schema": schema,
        "options": {k: v for k, v in module["options"].items() if k in schema},
    }


def list_defaults() -> list[dict]:
    """Return editor entries with saved defaults merged over built-in values."""
    saved = load_defaults(watched=True)
    plugins = init_plugins([])
    modules = module_catalog(plugins)
    for module in modules:
        entry = saved.get(module["type"], {}).get(module["name"], {})
        options = _in_todays_names(plugins, module, entry.get("options", {}))
        module["options"] = {**module["options"], **options}
        if options and module["type"] == "plugin":
            module["gaps"] = _gaps_with(plugins, module["name"], options)
        if module["type"] == "plugin" and "enabled" in entry:
            module["enabled"] = entry["enabled"]
    return modules


def standings() -> dict[str, str]:
    """What each plugin would do now for a new creature, by its name (blocking)."""
    modules = (m for m in list_defaults() if m["type"] == "plugin")
    return {m["name"]: m["standing"] for m in modules if m["standing"]}


def _gaps_with(
    plugins: "PluginManager", name: str, options: dict[str, Any]
) -> list[dict]:
    """What a plugin does not hold back with ``options``, as its entry says it.

    Options it does not accept count as not set.
    """
    plugin = plugins.get_plugin(name)
    try:
        plugin.set_options(options)
    except ValueError as exc:
        logger.warning("Saved options do not fit", plugin_name=name, error=str(exc))
    return list(plugins.ask(plugin, "gaps") or ())


def _in_todays_names(
    plugins: "PluginManager", module: dict, options: dict[str, Any]
) -> dict[str, Any]:
    """``options`` without what an earlier version saved and this one does not have."""
    if module["type"] != "plugin":
        return {k: v for k, v in options.items() if k in module["schema"]}
    return plugins.get_plugin(module["name"]).current_options(options)


def drop_default(module_type: str, name: str, option: str) -> None:
    """Forget the saved default of one option, which another setting holds now."""
    path = defaults_path()
    if option not in _saved_options(module_type, name):
        return
    with FileLock(path.with_suffix(".lock")):
        saved = load_defaults(watched=True)
        saved[module_type][name]["options"].pop(option, None)
        text = json.dumps(saved, ensure_ascii=False, indent=2, sort_keys=True)
        write_atomic(path, text.encode("utf-8"))


def _saved_options(module_type: str, name: str) -> dict[str, Any]:
    entry = load_defaults(watched=True).get(module_type, {}).get(name, {})
    return entry.get("options") or {}


def patch_defaults(
    module_type: str,
    name: str,
    values: dict[str, Any],
    *,
    enabled: bool | None = None,
    watched_only: bool | None = None,
) -> dict:
    """Validate and atomically patch one module without changing other fields.

    ``watched_only`` limits the entry to sessions that a person sees.
    """
    plugins = init_plugins([])
    offered = module_catalog(plugins)
    module = next(
        (m for m in offered if m["type"] == module_type and m["name"] == name),
        None,
    )
    if module is None:
        raise KeyError(name)
    if enabled is not None and module_type != "plugin":
        raise ValueError("Only plugins support enablement")
    validators = {
        "tool": validate_tool_options,
        "native_tool": validate_native_tool_options,
        "plugin": validate_plugin_options,
    }
    values = _in_todays_names(plugins, module, values)
    validators[module_type](name, values, module["schema"])
    path = defaults_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path.with_suffix(".lock")):
        saved = load_defaults(watched=True)
        entry = saved.setdefault(module_type, {}).setdefault(name, {})
        before = _in_todays_names(plugins, module, entry.get("options", {}))
        candidate = {**before, **values}
        cleaned = validators[module_type](name, candidate, module["schema"])
        if module_type == "plugin" and cleaned:
            plugins.set_plugin_options(name, cleaned)
        entry["options"] = cleaned
        if enabled is not None:
            entry["enabled"] = enabled
        if watched_only is not None:
            entry["watched_only"] = watched_only
        text = json.dumps(saved, ensure_ascii=False, indent=2, sort_keys=True)
        write_atomic(path, text.encode("utf-8"))

    return {
        "options": {**module["options"], **cleaned},
        "enabled": entry.get("enabled", module["enabled"]),
    }
