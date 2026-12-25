"""The guards of a creature whose session from elsewhere asks for less of them.

A guard is a plugin that checks calls, as ``sandbox`` and ``permgate``. Until the user
allows it, each stands as it does for a new creature of the same config here.
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from kohakuterrarium.core.config.foreign.parts import (
    HERE,
    Part,
    off_part,
    wider_part,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ROW = "plugin_options"


class HeldGuards:
    """What a session says against the guards of one creature and is not followed."""

    def __init__(
        self,
        may: Callable[[Part], bool] = lambda _part: True,
        defaults: Mapping[str, Any] | None = None,
    ) -> None:
        self._may = may
        self._defaults = defaults or {}
        # Whether the session began here, or the user allowed all of it.
        self.is_own = may(HERE)
        self._agent = ""
        self.allowed: list[Part] = []
        self._off: dict[str, Part] = {}
        self._wide: dict[str, Part] = {}
        # The options that let more through and are followed.
        self._followed: dict[str, Part] = {}
        self._rows: dict[str, Any] = {}
        # The options by the config, where the user's own defaults say otherwise.
        self._before: dict[str, dict[str, Any]] = {}
        # Those that a new creature would have on, and those that were on last.
        self._new: set[str] | None = None
        self._on: set[str] = set()

    @property
    def parts(self) -> list[Part]:
        """What is not followed, for the list the user sees."""
        return [*self._off.values(), *self._wide.values(), *self.allowed]

    def stand_as_new(self, agent: Any, chosen: Iterable[str]) -> None:
        """Give the guards what the user's defaults say for a new creature.

        ``chosen`` are the plugins that the session has on.
        """
        self._agent, manager = agent.config.name, agent.plugins
        if not self.is_own:
            configured = _configured(agent.config)
            for name, entry in self._defaults.items():
                if entry and _is_guard(manager.get_plugin(name)):
                    try:
                        self._stand(manager, name, entry, configured, set(chosen))
                    except Exception:
                        logger.warning("Default not given", of=name, exc_info=True)
        self._new = _on(manager)

    def _stand(
        self,
        manager: Any,
        name: str,
        entry: Mapping[str, Any],
        configured: Mapping[str, Any],
        chosen: set[str],
    ) -> None:
        spec, plugin = configured.get(name), manager.get_plugin(name)
        if not manager.is_enabled(name) and (
            spec is not None
            or not entry.get("enabled")
            or self._may(self._off_of(name))
        ):
            return
        before = plugin.get_options()
        own = (spec or {}).get("options") or {}
        schema = type(plugin).option_schema()
        given = entry.get("options") or {}
        plugin.set_options(
            {k: v for k, v in given.items() if k in schema and k not in own}
        )
        if not manager.is_enabled(name):
            manager.enable(name, by_hand=False)
            if name not in chosen:
                self._off[name] = self._off_of(name)
                return
        if _lets_more(plugin, before):
            self._before[name] = before
            shown = _changes(plugin.get_options(), before)
            self._wide[name] = wider_part(name, self._agent, {}, shown)

    def stays_on(self, plugin: Any) -> bool:
        """Whether ``plugin`` stays on, though the session has it off."""
        if not _is_guard(plugin) or self._may(part := self._off_of(plugin.name)):
            return False
        self._off[plugin.name] = part
        return True

    def restored(self, agent: Any) -> None:
        """The plugins are on and off as they will be."""
        self._on = _on(agent.plugins)

    def standing_here(self, agent: Any) -> list[Part]:
        """What the session says of its guards that the user of this KT chose."""
        manager, followed = getattr(agent, "plugins", None), self._followed.values()
        if not self.is_own or manager is None:
            return [HERE, *followed] if self.is_own else [*followed]
        return [HERE, *followed, *self._all_off(manager, _on(manager))]

    def options(self, agent: Any, saved: Any) -> Any:
        """The saved plugin options without those that let more through."""
        manager = getattr(agent, "plugins", None)
        if manager is None or not isinstance(saved, Mapping):
            return saved
        kept = {}
        for name, values in saved.items():
            if self._holds(manager, str(name), values):
                self._rows[name] = values
            else:
                kept[name] = values
        return kept

    def _holds(self, manager: Any, name: str, values: Any) -> bool:
        plugin = manager.get_plugin(name)
        if not _is_guard(plugin) or not isinstance(values, Mapping):
            return False
        own = wider_part(name, self._agent, values)
        if self._may(own) or self._may(wider_part(name, "", values)):
            self._followed[name] = own
            self._wide.pop(name, None)
            return False
        if name not in (self._new if self._new is not None else _on(manager)):
            return False
        now = plugin.get_options()
        said = {**self._before.get(name, now), **plugin.current_options(dict(values))}
        if not _lets_more(plugin, said):
            self._wide.pop(name, None)
            return False
        self._wide[name] = wider_part(name, self._agent, values, _changes(now, said))
        return True

    def saved_options(self, options: Mapping[str, Any]) -> dict[str, Any]:
        """``options`` as they are saved; what the user set since replaces the held."""
        for name in options:
            if self._rows.pop(name, None) is not None:
                self._wide.pop(name, None)
        return {**self._rows, **options}

    def chosen(
        self, agent: Any, enabled: Iterable[str]
    ) -> tuple[list[str], list[Part]]:
        """``enabled`` as it is saved, and which guards the user has off."""
        self._agent, on = agent.config.name, set(enabled)
        for name in [name for name in self._off if name not in on]:
            del self._off[name]
        off = [
            part
            for part in self._all_off(agent.plugins, on)
            if self.is_own or part.name in self._on
        ]
        self._on = on
        return sorted(on - self._off.keys()), off

    def _all_off(self, manager: Any, on: set[str]) -> list[Part]:
        names = {one["name"] for one in manager.list_plugins()} - on
        return [
            self._off_of(name)
            for name in sorted(names)
            if _is_guard(manager.get_plugin(name))
        ]

    def _off_of(self, plugin: str) -> Part:
        return off_part(plugin, self._agent)


def guard_parts(agent: Any, options: Mapping[str, Any]) -> list[Part]:
    """What stands for the options of the guards among ``options``."""
    manager = getattr(agent, "plugins", None)
    return [
        wider_part(str(name), agent.config.name, values)
        for name, values in options.items()
        if manager is not None and _is_guard(manager.get_plugin(name))
    ]


def _is_guard(plugin: Any) -> bool:
    return bool(getattr(plugin, "guards_calls", False))


def _on(manager: Any) -> set[str]:
    return {one["name"] for one in manager.list_plugins() if one["enabled"]}


def _configured(config: Any) -> dict[str, Mapping[str, Any]]:
    specs = getattr(config, "plugins", None) or []
    return {
        str(one.get("name")): one if isinstance(one, Mapping) else {}
        for one in ({"name": x} if isinstance(x, str) else x for x in specs)
    }


def _lets_more(plugin: Any, options: dict[str, Any]) -> bool:
    try:
        return plugin.lets_more_through(options)
    except Exception:
        logger.warning("Options not compared", of=plugin.name, exc_info=True)
        return True


def _changes(now: Mapping[str, Any], said: Mapping[str, Any]) -> str:
    return ", ".join(
        f"{key}: {_plain(value)}"
        for key, value in said.items()
        if value != now.get(key)
    )


def _plain(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return " ".join(map(str, value)) or "-"
    return "-" if value is None else str(value)


__all__ = ["HeldGuards", "ROW", "guard_parts"]
