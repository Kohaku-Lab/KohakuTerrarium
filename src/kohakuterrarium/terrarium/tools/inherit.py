"""Pass a spawning creature's plugin policies on to the creature it spawns."""

from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugin_catalog import resolve_plugin_specs
from kohakuterrarium.core.agent.history.selection import persist_plugin_selection
from kohakuterrarium.utils.limits import limits_of


def _enabled_plugins(agent: Any) -> list[Any]:
    manager = getattr(agent, "plugins", None)
    if manager is None:
        return []
    names = [p["name"] for p in manager.list_plugins() if p.get("enabled")]
    return [plugin for name in names if (plugin := manager.get_plugin(name))]


def child_working_dir(parent_dir: str, pwd: str) -> str:
    """``pwd`` as an absolute, symlink-free path; relative to ``parent_dir``.

    Environment variables in ``pwd`` are left as written, never expanded.
    """
    if not pwd:
        return ""
    path = Path(pwd).expanduser()
    if not path.is_absolute():
        path = Path(parent_dir or ".") / path
    return str(path.resolve())


def child_workspace_refusal(parent_agent: Any, pwd: str) -> str | None:
    """Why ``parent_agent`` may not spawn a creature working in ``pwd``."""
    if not pwd:
        return None
    if "$" in pwd:
        return "a working directory may not contain '$'"
    limits = limits_of(parent_agent)
    if limits is not None and limits.refusal(pwd, "write"):
        return "this folder is not open to your account"
    for plugin in _enabled_plugins(parent_agent):
        reason = plugin.refuses_child_workspace(pwd)
        if reason:
            return f"{plugin.name}: {reason}"
    return None


def _configured_options(agent: Any, plugin_name: str) -> dict[str, Any]:
    """The options ``agent``'s own config sets for ``plugin_name``."""
    config = getattr(agent, "config", None)
    specs = resolve_plugin_specs(list(getattr(config, "default_plugins", None) or []))
    specs.extend(getattr(config, "plugins", None) or [])
    configured: dict[str, Any] = {}
    for spec in specs:
        if isinstance(spec, dict) and spec.get("name") == plugin_name:
            configured.update(spec.get("options") or {})
    return configured


async def inherit_plugin_options(
    parent_agent: Any,
    child_agent: Any,
    working_dir: str,
    *,
    only: tuple[str, ...] | None = None,
) -> list[str]:
    """Apply every option set a parent plugin passes on; return their names.

    ``working_dir`` is the child's absolute working directory, ``only`` limits
    the plugins that pass something on. Raises when
    the child cannot take an option set, so the caller can undo the spawn.
    """
    inherited: list[str] = []
    manager = getattr(child_agent, "plugins", None)
    for plugin in _enabled_plugins(parent_agent):
        name = plugin.name
        if only is not None and name not in only:
            continue
        options = plugin.options_for_child(
            _configured_options(child_agent, name),
            working_dir,
            active=manager is not None
            and manager.get_plugin(name) is not None
            and manager.is_enabled(name),
        )
        if options is None:
            continue
        if manager is None or manager.get_plugin(name) is None:
            raise KeyError(f"the spawned creature has no {name!r} plugin")
        if not manager.is_enabled(name):
            manager.enable(name, by_hand=False)
            await manager.load_pending()
        child_agent.plugin_options.set(name, options)
        inherited.append(name)
    if inherited:
        persist_plugin_selection(
            child_agent, [p["name"] for p in manager.list_plugins() if p.get("enabled")]
        )
    return inherited
