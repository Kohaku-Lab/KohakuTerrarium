"""Bootstrap plugin loading — config + package discovery."""

import importlib
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.bootstrap.problems import config_note, config_problem
from kohakuterrarium.bootstrap.unknown import (
    misnamed_hooks,
    no_plugin,
    unknown_options,
)
from kohakuterrarium.builtins.plugin_catalog import (
    in_subagents,
    is_default_on,
    list_catalog_plugins,
    lookup_plugin,
    resolve_plugin_specs,
)
from kohakuterrarium.core.loader import CodeLeftOutError, ModuleLoader, Part
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.listing import SAID
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.packages.gone import gone_plugin, lost_limits
from kohakuterrarium.packages.resolve import declared_by, ensure_package_importable
from kohakuterrarium.packages.walk import is_gone, is_shown, list_packages
from kohakuterrarium.packages.words import said_by_package
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

A_PLUGIN = Part("plugin", BasePlugin)


def init_plugins(
    plugin_configs: list[dict[str, Any]],
    loader: ModuleLoader | None = None,
    default_plugins: list[str] | None = None,
    default_plugin_specs: list[dict[str, Any]] | None = None,
    *,
    strict: bool = False,
    catalog_defaults: bool = True,
    for_subagent: bool = False,
    tells_limits: bool = True,
) -> PluginManager:
    """Load configured plugins and register discovered plugins as disabled.

    Strict mode rejects configured plugin failures because silently dropping a
    policy plugin is unsafe. Discovery remains lenient so unrelated broken
    packages cannot block the agent. ``catalog_defaults=False`` discovers the
    default-on catalog plugins disabled too (a host with no chat client).
    ``for_subagent`` discovers nothing but the default-on ones that a sub-agent
    has a use for: nobody turns on another one in it. ``tells_limits=False`` leaves it to
    the creature to say what became of the limits of a plugin that is gone.
    """
    manager = PluginManager()
    merged_configs = _merge_default_plugin_specs(
        plugin_configs or [], default_plugins or [], default_plugin_specs or []
    )
    config_names: set[str] = set()

    # Make package modules importable before loading configured package plugins.
    _pre_import_packages_for_config(merged_configs)

    # Configured plugins are active unless the entry says ``enabled: false``.
    for cfg in merged_configs:
        plugin = _load_one(
            cfg, loader, strict=strict, configured=True, tells_limits=tells_limits
        )
        if plugin:
            config_names.add(plugin.name)
            manager.register(plugin)
            if isinstance(cfg, dict) and cfg.get("enabled") is False:
                manager.disable(plugin.name, by_hand=False)

    if for_subagent:
        useful = [spec for spec in list_catalog_plugins() if in_subagents(spec["name"])]
        _discover_catalog_plugins(manager, config_names, loader, useful)
        return manager

    # Unconfigured catalog plugins remain available for runtime enablement.
    _discover_catalog_plugins(
        manager, config_names, loader, list_catalog_plugins(), catalog_defaults
    )

    # Unconfigured package plugins also remain available but inactive.
    _discover_package_plugins(manager, config_names, loader)

    return manager


def load_plugin(name: str) -> BasePlugin | None:
    """The plugin called ``name`` of KohakuTerrarium or of a package, or None."""
    return _load_one({"name": name}, None)


def _pre_import_packages_for_config(plugin_configs: list[dict[str, Any]]) -> None:
    """Expose installed package modules before loading configured plugins.

    Config entries identify Python modules rather than package names, so every
    installed package must be made importable when any package plugin is used.
    """
    if not plugin_configs:
        return
    has_package_plugin = any(
        isinstance(cfg, dict) and cfg.get("type", "package") == "package"
        for cfg in plugin_configs
    )
    if not has_package_plugin:
        return
    try:
        for pkg in list_packages():
            name = pkg.get("name", "")
            if name:
                ensure_package_importable(name)
    except Exception as e:
        logger.warning(
            "Pre-import package walk failed; falling back to Phase-2 discovery",
            error=str(e),
            exc_info=True,
        )


def _discover_catalog_plugins(
    manager: PluginManager,
    already_loaded: set[str],
    loader: ModuleLoader | None,
    specs: list[dict[str, Any]],
    defaults: bool = True,
) -> None:
    """Register unconfigured built-in plugins as available, disabled unless default-on."""
    for spec in specs:
        name = spec.get("name", "")
        if not name or name in already_loaded:
            continue
        plugin = _load_one(spec, loader)
        if plugin:
            manager.register(plugin)
            # Discovery activates only the catalog's listed default-on plugins.
            if defaults and is_default_on(name):
                manager.mark_default_on(name)
            else:
                manager.disable(name, by_hand=False)


def _merge_default_plugin_specs(
    plugin_configs: list[dict[str, Any]],
    default_plugins: list[str],
    default_plugin_specs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    defaults = list(default_plugin_specs) + resolve_plugin_specs(default_plugins)
    explicit_names = {
        cfg.get("name")
        for cfg in plugin_configs
        if isinstance(cfg, dict) and cfg.get("name")
    }
    merged = list(plugin_configs)
    for spec in defaults:
        if spec.get("name") in explicit_names:
            continue
        merged.append(spec)
    return merged


def _load_one(
    cfg: dict[str, Any] | str,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
    configured: bool = False,
    package: str = "",
    tells_limits: bool = True,
) -> BasePlugin | None:
    """Load one plugin.

    One that cannot be used raises in strict mode; one that is ``configured`` or
    comes with an installed ``package`` is noted.
    """

    def unusable(message: str, **log_fields: Any) -> None:
        if package:
            message = f"@{package}: {message}"
        if strict or configured or package:
            config_problem(strict, message, plugin_name=name, **log_fields)
        else:
            logger.warning(message, plugin_name=name)

    if isinstance(cfg, str):
        cfg = {"name": cfg}

    name = cfg.get("name", "")
    module = cfg.get("module", "")
    class_name = cfg.get("class", cfg.get("class_name", ""))
    options = cfg.get("options", {})

    if configured and name and lookup_plugin(name) is None:
        if gone := gone_plugin(name, module):
            in_use = cfg.get("enabled") is not False
            limits = lost_limits(name, options, module) if in_use else []
            for limit in limits if tells_limits else ():
                config_note(limit.lost, first=True)
            if not limits:
                config_note(gone)
            return None

    ptype = cfg.get("type", "package")
    # Name-only entries prefer the built-in catalog before installed packages.
    if name and not module:
        resolved = _resolve_from_catalog(name) or _resolve_from_packages(name)
        if resolved:
            module, class_name = resolved
            ptype = "package"
        else:
            unusable(no_plugin(name))
            return None

    if not module or not class_name:
        unusable(f"Plugin {name!r} is missing module/class")
        return None

    if module.startswith("kohakuterrarium."):
        ptype = "package"
    try:
        if loader is None:
            loader, ptype = ModuleLoader(), "package"
        plugin = loader.load_instance(
            module, class_name, module_type=ptype, options=options, part=A_PLUGIN
        )
        if name:
            plugin.name = name
        elif not getattr(plugin, "name", "") or plugin.name == "unnamed":
            plugin.name = name
        if not getattr(plugin, "description", "") and cfg.get("description"):
            plugin.description = cfg["description"]
        if not module.startswith("kohakuterrarium."):
            said = said_by_package("plugin", plugin.name, _options_of(plugin))
            plugin.description_i18n = said.about
            plugin.option_words = said.options
            _, declared = declared_by("plugins", plugin.name) or ("", {})
            for key in SAID:
                if key in declared:
                    setattr(plugin, key, declared[key])
            if not is_shown(declared):
                plugin.listed = False
        if configured:
            for note in unknown_options(plugin, options or {}):
                config_note(note)
        if (configured or package) and not module.startswith("kohakuterrarium."):
            for note in misnamed_hooks(plugin):
                config_note(f"@{package}: {note}" if package else note)
        return plugin

    except ConfigError:
        raise
    except CodeLeftOutError as e:
        logger.info("Plugin left out", plugin_name=name, reason=str(e))
        return None
    except Exception as e:
        note = f"Failed to load plugin {name!r} ({module}.{class_name}): {e}"
        unusable(note, cause=e)
        logger.debug("Plugin failure", plugin_name=name, exc_info=True)
        guard = _guard_that_fails(module, class_name, name, e) if configured else None
        if guard is not None:
            guard.fault_note = note
        return guard


def _guard_that_fails(
    module: str, class_name: str, name: str, error: Exception
) -> BasePlugin | None:
    """In the place of a guard of KT that its config cannot make: it refuses each call."""
    if not module.startswith("kohakuterrarium."):
        return None
    try:
        guard = getattr(importlib.import_module(module), class_name)()
    except Exception:
        return None
    if not isinstance(guard, BasePlugin) or not guard.refuses_unchecked:
        return None
    guard.name, guard.fault = name or guard.name, error
    return guard


def _options_of(plugin: BasePlugin) -> dict[str, Any]:
    """The options a plugin declares; none where it fails to say them."""
    try:
        return type(plugin).option_schema() or {}
    except Exception:
        return {}


def _discover_package_plugins(
    manager: PluginManager, already_loaded: set[str], loader: ModuleLoader | None
) -> None:
    """Scan installed packages and register undiscovered plugins as disabled."""
    try:
        packages = list_packages()
    except Exception as e:
        logger.warning(
            "Failed to list packages for plugin discovery", error=str(e), exc_info=True
        )
        return

    for pkg in packages:
        if not pkg.get("plugins"):
            continue
        # Package discovery may target modules outside the active environment.
        ensure_package_importable(pkg["name"])
        for plugin_def in pkg.get("plugins", []):
            if not isinstance(plugin_def, dict):
                continue
            name = plugin_def.get("name", "")
            if not name or name in already_loaded or is_gone(plugin_def):
                continue
            plugin = _load_one(plugin_def, loader, package=pkg["name"])
            if plugin:
                manager.register(plugin)
                # Discovery must not activate policy implicitly.
                manager.disable(name, by_hand=False)


def _resolve_from_catalog(name: str) -> tuple[str, str] | None:
    """Find a built-in plugin by name in the catalog."""
    spec = lookup_plugin(name)
    if spec is None:
        return None
    module = spec.get("module", "")
    cls = spec.get("class") or spec.get("class_name", "")
    if module and cls:
        return (module, cls)
    return None


def _resolve_from_packages(name: str) -> tuple[str, str] | None:
    """Find a plugin by name in installed packages."""
    try:
        for pkg in list_packages():
            for pdef in pkg.get("plugins", []):
                if isinstance(pdef, dict) and pdef.get("name") == name:
                    ensure_package_importable(pkg["name"])
                    module = pdef.get("module", "")
                    cls = pdef.get("class") or pdef.get("class_name", "")
                    if module and cls:
                        return (module, cls)
    except Exception as e:
        logger.warning(
            "Failed to resolve plugin from packages", error=str(e), exc_info=True
        )
    return None
