"""Built-in plugin catalog and default-pack expansion."""

from typing import Any

from kohakuterrarium.utils.deferred import import_module
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_PLUGINS: dict[str, dict[str, str]] = {
    "browser": {
        "module": "kohakuterrarium.builtins.plugins.browser.plugin",
        "class": "BrowserPlugin",
    },
    "budget": {
        "module": "kohakuterrarium.builtins.plugins.budget.plugin",
        "class": "BudgetPlugin",
    },
    "compact.auto": {
        "module": "kohakuterrarium.builtins.plugins.compact.auto",
        "class": "AutoCompactPlugin",
    },
    "computer": {
        "module": "kohakuterrarium.builtins.plugins.computer.plugin",
        "class": "ComputerPlugin",
    },
    "goal": {
        "module": "kohakuterrarium.terrarium.drive.goal_plugin.plugin",
        "class": "GoalPlugin",
    },
    "permgate": {
        "module": "kohakuterrarium.builtins.plugins.permgate.plugin",
        "class": "PermGatePlugin",
    },
    "gems": {
        "module": "kohakuterrarium.builtins.plugins.gems.plugin",
        "class": "GemsPlugin",
    },
    "persistent": {
        "module": "kohakuterrarium.builtins.plugins.persistent.plugin",
        "class": "PersistentPlugin",
    },
    "repeat_guard": {
        "module": "kohakuterrarium.builtins.plugins.repeat_guard.plugin",
        "class": "RepeatGuardPlugin",
    },
    "sandbox": {
        "module": "kohakuterrarium.builtins.plugins.sandbox.plugin",
        "class": "SandboxPlugin",
    },
    "ui.apps": {
        "module": "kohakuterrarium.builtins.plugins.apps.plugin",
        "class": "AppsPlugin",
    },
    "ui.declarative": {
        "module": "kohakuterrarium.builtins.plugins.ui_declarative.plugin",
        "class": "UiDeclarativePlugin",
    },
    "ui.view": {
        "module": "kohakuterrarium.builtins.plugins.view.plugin",
        "class": "ViewPlugin",
    },
}

# Catalog plugins discovered enabled. The ui.* ones gate themselves on the attached
# clients' renderers; repeat_guard adds no prompt or tool, only a block message;
# persistent adds its prompt and tool only while the user has the mode on, browser
# and computer only once the user opened them in the settings.
_DEFAULT_ON: frozenset[str] = frozenset(
    {
        "browser",
        "computer",
        "persistent",
        "repeat_guard",
        "ui.apps",
        "ui.declarative",
        "ui.view",
    }
)

# Those of them that a sub-agent has too: the others give tools and commands, or
# teach what a client draws, and a sub-agent answers its creature only.
_IN_SUBAGENTS: frozenset[str] = frozenset({"repeat_guard"})

# Those of them that a selection saved by KohakuTerrarium 2 could not name.
NEW_SINCE_2: frozenset[str] = frozenset({"browser", "computer", "persistent"})

# Those that used to be off until somebody turned them on: on in an older
# selection, they were chosen; off, nobody had turned them off.
ONCE_OPT_IN: frozenset[str] = frozenset({"browser"})

# Those that were off by default in every selection that does not say which were on.
ON_SINCE_3: frozenset[str] = frozenset({"ui.view"})

# Plugin packs are syntactic sugar for opting into multiple plugins by
# name. Budget is intentionally NOT bundled into any default pack — it
# is opt-in per agent / sub-agent and must be requested explicitly with
# its own ``options`` so its axes are visible at the call site.
_PACKS: dict[str, list[str]] = {
    "auto-compact": ["compact.auto"],
}


def import_plugins() -> None:
    """Import every plugin of the catalog; one that cannot be is told of when used."""
    for spec in _PLUGINS.values():
        try:
            import_module(spec["module"])
        except Exception as exc:  # noqa: BLE001
            logger.debug("A plugin does not import", module=spec["module"], error=exc)


def lookup_plugin(name: str) -> dict[str, str] | None:
    """Return the catalog spec for a built-in plugin name, or ``None``."""
    spec = _PLUGINS.get(name)
    return dict(spec) if spec else None


def is_default_on(name: str) -> bool:
    """Whether catalog discovery registers ``name`` enabled."""
    return name in _DEFAULT_ON


def default_on() -> frozenset[str]:
    """The names catalog discovery registers enabled."""
    return _DEFAULT_ON


def in_subagents(name: str) -> bool:
    """Whether every sub-agent has the default-on plugin ``name``."""
    return name in _IN_SUBAGENTS


def list_catalog_plugins() -> list[dict[str, Any]]:
    """Return all built-in plugins from the catalog as load-spec dicts.

    Used by ``bootstrap.plugins`` to register catalog-listed plugins
    as available (disabled, except ``is_default_on`` ones) so they appear in
    the frontend's plugin list (Plugins tab) without requiring an explicit
    entry in the agent's YAML config.
    """
    return [
        {"name": name, "type": "package", **dict(spec)}
        for name, spec in _PLUGINS.items()
    ]


def resolve_plugin_specs(names: list[str]) -> list[dict[str, Any]]:
    """Expand built-in plugin pack names and aliases into plugin specs."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for name in names or []:
        for resolved in _PACKS.get(name, [name]):
            if resolved in seen:
                continue
            spec = _PLUGINS.get(resolved)
            if spec is None:
                logger.warning("unknown_default_plugin", plugin_name=resolved)
                continue
            seen.add(resolved)
            out.append({"name": resolved, "type": "package", **spec})
    return out
