"""Pass a spawning creature's plugin policies on to the creature it spawns."""

from collections.abc import Callable, Collection, Iterator, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugin_catalog import is_default_on, resolve_plugin_specs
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


def child_workspace_refusal(
    parent_agent: Any, pwd: str, *, elsewhere: bool = False
) -> str | None:
    """Why ``parent_agent`` may not spawn a creature working in ``pwd``.

    With ``elsewhere`` the folder is on another machine, which judges by itself
    whether it is open to the account.
    """
    if not pwd:
        return None
    if "$" in pwd:
        return "a working directory may not contain '$'"
    limits = None if elsewhere else limits_of(parent_agent)
    if limits is not None and limits.refusal(pwd, "write"):
        return "your account cannot use this folder"
    for plugin in _enabled_plugins(parent_agent):
        reason = plugin.refuses_child_workspace(pwd)
        if reason:
            return f"{plugin.name}: {reason}"
    return None


def _specs(config: Any) -> list[Any]:
    """The plugin entries of a config; a later one of a name overrides."""
    specs = resolve_plugin_specs(list(getattr(config, "default_plugins", None) or []))
    specs.extend(getattr(config, "plugins", None) or [])
    return specs


def _configured_options(config: Any, plugin_name: str) -> dict[str, Any]:
    """The options a creature's config sets for ``plugin_name``."""
    configured: dict[str, Any] = {}
    for spec in _specs(config):
        if isinstance(spec, dict) and spec.get("name") == plugin_name:
            configured.update(spec.get("options") or {})
    return configured


def runs_plugin(config: Any, plugin_name: str) -> bool:
    """Whether a creature built from ``config`` starts with the plugin on."""
    runs = is_default_on(plugin_name)
    for spec in _specs(config):
        if spec == plugin_name:
            runs = True
        elif isinstance(spec, dict) and spec.get("name") == plugin_name:
            runs = spec.get("enabled") is not False
    return runs


def passed_on(
    parent_agent: Any,
    child_config: Any,
    working_dir: str,
    is_active: Callable[[str], bool],
    *,
    only: tuple[str, ...] | None = None,
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Each plugin of the parent that passes options on, with those options.

    ``working_dir`` is the child's absolute working directory, ``only`` limits
    the plugins; ``is_active`` tells whether the child itself runs one.
    """
    for plugin in _enabled_plugins(parent_agent):
        name = plugin.name
        if only is not None and name not in only:
            continue
        options = plugin.options_for_child(
            _configured_options(child_config, name),
            working_dir,
            active=is_active(name),
        )
        if options is not None:
            yield name, options


def kept_by_hand(agent: Any) -> list[str]:
    """The plugins that children of ``agent`` have on as if the user had chosen it."""
    return [p.name for p in _enabled_plugins(agent) if p.is_kept_on_by_hand()]


async def take_options(
    child_agent: Any,
    passed: Mapping[str, dict[str, Any]],
    by_hand: Collection[str] = (),
) -> None:
    """Run a child under the options its parent passes on; raises when it cannot."""
    manager = getattr(child_agent, "plugins", None)
    for name, options in passed.items():
        if manager is None or manager.get_plugin(name) is None:
            raise KeyError(f"the spawned creature has no {name!r} plugin")
        if not manager.is_enabled(name) or name in by_hand:
            manager.enable(name, by_hand=name in by_hand)
            await manager.load_pending()
        child_agent.plugin_options.set(name, options)
    if passed:
        persist_plugin_selection(
            child_agent, [p["name"] for p in manager.list_plugins() if p.get("enabled")]
        )


def inherited_settings(
    parent_agent: Any,
    child_agent: Any,
    working_dir: str,
    *,
    only: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """The settings (``creature.settling``) a child that was built has from its parent.

    ``working_dir`` is the child's absolute working directory, ``only`` limits
    the plugins that pass something on.
    """
    manager = getattr(child_agent, "plugins", None)

    def is_active(name: str) -> bool:
        return (
            manager is not None
            and manager.get_plugin(name) is not None
            and manager.is_enabled(name)
        )

    config = getattr(child_agent, "config", None)
    passed = passed_on(parent_agent, config, working_dir, is_active, only=only)
    return {"plugins": dict(passed), "by_hand": kept_by_hand(parent_agent)}
