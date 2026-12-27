"""Limits of a creature that were set at a plugin its package does not have any more."""

from collections.abc import Collection, Mapping
from typing import Any

from kohakuterrarium.packages.gone import LostLimit, flat_options, lost_limits
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class LostLimits:
    """Puts them where KT has such a limit today, and says so.

    What the user set there goes before. Where one cannot be put, or was turned off
    since, the user reads that it does not hold.
    """

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        # By the plugin that is gone: its options, and the limits they set.
        self._options: dict[str, dict[str, Any]] = {}
        self._limits: dict[str, list[LostLimit]] = {}

    def of_config(self, plugins: Any) -> None:
        """Hold those of the config for as long as this creature runs."""
        for entry in plugins or ():
            if not isinstance(entry, dict) or entry.get("enabled") is False:
                continue
            name = entry.get("name", "")
            self._know(name, entry.get("options"), entry.get("module", ""))
            for limit in self._limits.get(name, ()):
                if self._takes(limit) and self._put(
                    limit.plugin, {limit.option: limit.value}
                ):
                    self._agent.plugins.enable(limit.plugin, by_hand=False)
        self.check()

    def carry(
        self, name: str, options: Any, *, weaker: bool = False
    ) -> dict[str, dict[str, Any]]:
        """The options, by plugin, that hold what ``options`` set at the plugin ``name``.

        They go before what its config says there; ``weaker`` ones hold only when the
        config sets no limit.
        """
        before = self._limits.get(name, [])
        if weaker and before:
            return {}
        self._know(name, options, weaker=weaker)
        now: dict[str, dict[str, Any]] = {}
        for limit in before:
            if limit.plugin and self._value(limit) == limit.value:
                now.setdefault(limit.plugin, {})[limit.option] = None
        for limit in self._limits.get(name, ()):
            if self._takes(limit) or now.get(limit.plugin, {}).keys() & {limit.option}:
                now.setdefault(limit.plugin, {})[limit.option] = limit.value
        return now

    def is_in_config(self, name: str) -> bool | None:
        """Whether the config turns the plugin ``name`` on; None when it does not say."""
        for entry in getattr(self._agent.config, "plugins", None) or ():
            if entry == name:
                return True
            if isinstance(entry, dict) and entry.get("name") == name:
                return entry.get("enabled") is not False
        return None

    def of_session(
        self, options: Mapping[str, Any], were_on: Collection[str] | None
    ) -> None:
        """Hold those of the plugins that ``were_on`` when the session was saved.

        ``options`` are the saved ones by plugin. ``were_on`` is None when the session
        does not say it.
        """
        for name, values in options.items():
            if self.is_in_config(name) if were_on is None else name in were_on:
                for plugin, held in self.carry(name, values).items():
                    self._put(plugin, held)
        for name, limits in self._limits.items():
            if were_on is not None and name not in were_on:
                continue
            for limit in limits:
                stands = limit.plugin and self._value(limit) == limit.value
                if stands and self._is_alone(limit):
                    self._agent.plugins.enable(limit.plugin, by_hand=False)

    def check(self) -> None:
        """Say first where each is held, or that nothing holds it."""
        notes = self._agent.config_notes
        for limit in [one for each in self._limits.values() for one in each]:
            fits = ""
            if self._stands(limit):
                fits = limit.held
            elif not self._is_held(limit):
                fits = limit.lost
            for note in {limit.held, limit.lost} - {fits}:
                if note in notes:
                    notes.remove(note)
            if fits and fits not in notes:
                logger.warning(fits, agent_name=self._agent.config.name)
                notes.insert(0, fits)

    def _know(
        self, name: str, options: Any, module: str = "", *, weaker: bool = False
    ) -> None:
        known, new = self._options.get(name, {}), flat_options(options)
        merged = {**new, **known} if weaker else {**known, **new}
        limits = lost_limits(name, merged, module)
        for former in self._limits.get(name, ()):
            if former not in limits:
                self._forget(former)
        self._limits[name] = limits
        self._options[name] = merged

    def _put(self, plugin: str, options: dict[str, Any]) -> bool:
        """Set ``options`` of the plugin that holds limits now, if it takes them."""
        try:
            self._agent.plugins.set_plugin_options(plugin, options)
        except ValueError as error:
            logger.warning("A limit is not taken", plugin_name=plugin, error=str(error))
            return False
        return True

    def _forget(self, limit: LostLimit) -> None:
        notes = self._agent.config_notes
        notes[:] = [note for note in notes if note not in (limit.held, limit.lost)]

    def _value(self, limit: LostLimit) -> Any:
        """What stands at the new place of ``limit``."""
        plugins = self._agent.plugins
        plugin = plugins.get_plugin(limit.plugin) if plugins and limit.plugin else None
        return plugin.get_options().get(limit.option) if plugin is not None else None

    def _takes(self, limit: LostLimit) -> bool:
        """Whether ``limit`` can be put at its new place, where nothing is set."""
        plugins = self._agent.plugins
        plugin = plugins.get_plugin(limit.plugin) if plugins and limit.plugin else None
        return (
            plugin is not None
            and plugin.get_options().get(limit.option, limit) is None
            and self._is_alone(limit)
        )

    def _is_alone(self, limit: LostLimit) -> bool:
        """Whether nothing else would begin to act if the plugin there were turned on."""
        plugins = self._agent.plugins
        if plugins.is_enabled(limit.plugin):
            return True
        options = plugins.get_plugin(limit.plugin).get_options()
        return not any(value for key, value in options.items() if key != limit.option)

    def _stands(self, limit: LostLimit) -> bool:
        """Whether its new place holds ``limit`` as it was."""
        return self._value(limit) == limit.value and self._is_held(limit)

    def _is_held(self, limit: LostLimit) -> bool:
        """Whether any limit is set at its new place, and the plugin there is on.

        Of one in two steps, ``soft`` and ``hard``, only the second one holds.
        """
        value = self._value(limit)
        if value is None or not self._agent.plugins.is_enabled(limit.plugin):
            return False
        if value == limit.value:
            return True
        match value:
            case Mapping():
                return bool(value.get(limit.step or "hard", value.get("limit")))
            case [_, hard]:
                return bool(hard)
        return bool(value)


def check_lost_limits(agent: Any) -> None:
    """Say anew of ``agent`` where its limits are, after its plugins changed."""
    if lost := getattr(agent, "lost_limits", None):
        lost.check()


__all__ = ["LostLimits", "check_lost_limits"]
