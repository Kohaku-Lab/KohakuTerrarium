"""Per-agent runtime overrides for plugin options.

Validate, apply, and persist session-scoped plugin option overrides.
"""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.history.selection import (
    PLUGIN_OPTIONS_STATE_SUFFIX,
    load_plugin_selection,
    persist_plugin_selection,
)
from kohakuterrarium.core.agent.notes.limits import check_lost_limits
from kohakuterrarium.core.agent.notes.missing_keys import saved_options
from kohakuterrarium.core.agent.tools.gate import prompt_is_stale
from kohakuterrarium.core.config.foreign.left_out import keep_options
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent

logger = get_logger(__name__)


class PluginOptions:
    """Session-wise option-override controller for plugins."""

    def __init__(self, agent: "Agent") -> None:
        self._agent = agent
        self._values: dict[str, dict[str, Any]] = {}
        # Saved for plugins that are not here now, or do not take them.
        self._absent: dict[str, dict[str, Any]] = {}

    def get(self, plugin_name: str) -> dict[str, Any]:
        """Return the current overrides for ``plugin_name`` (copy)."""
        return dict(self._values.get(plugin_name, {}))

    def list(self) -> dict[str, dict[str, Any]]:
        """Return a deep copy of every overridden plugin's options."""
        return {name: dict(opts) for name, opts in self._values.items()}

    def set_in_session(self) -> dict[str, dict[str, Any]]:
        """Every option that was set for the running creature, also of a plugin that is not
        here now."""
        return {**self._absent, **self._values}

    def set(self, plugin_name: str, values: dict[str, Any]) -> dict[str, Any]:
        """Apply option overrides to a plugin instance + persist.

        Returns the plugin's full post-merge options dict.
        Raises ``KeyError`` if the plugin is not registered.
        Raises ``ValueError`` (subclass ``PluginOptionError``) on
        invalid input — unknown keys, wrong types, out-of-range values.
        """
        manager = getattr(self._agent, "plugins", None)
        if manager is None:
            raise KeyError(plugin_name)
        applied = manager.set_plugin_options(plugin_name, values or {})
        keys = self.get(plugin_name).keys() | (values or {}).keys()
        overrides = {key: applied[key] for key in keys if key in applied}
        if overrides:
            self._values[plugin_name] = overrides
        else:
            self._values.pop(plugin_name, None)
        self._absent.pop(plugin_name, None)
        self._persist()
        check_lost_limits(self._agent)
        prompt_is_stale(self._agent)
        return applied

    def apply(self) -> None:
        """Apply stored overrides to live plugins.

        Those that no plugin takes now are logged and stay saved for the next time.
        """
        data = self._load_private_state()
        if not isinstance(data, dict):
            return
        manager = getattr(self._agent, "plugins", None)
        if manager is None:
            return
        self._absent.clear()
        saved, data = data, self._with_limits_at_their_place(data)
        for plugin_name, values in data.items():
            if not isinstance(values, dict) or not values:
                continue
            try:
                applied = manager.set_plugin_options(str(plugin_name), values)
            except KeyError:
                logger.debug(
                    "plugin_options apply skipped — plugin not registered",
                    agent=getattr(self._agent.config, "name", ""),
                    plugin_name=str(plugin_name),
                )
                self._absent[str(plugin_name)] = dict(values)
                continue
            except ValueError as exc:
                logger.warning(
                    "plugin_options apply invalid",
                    agent=getattr(self._agent.config, "name", ""),
                    plugin_name=str(plugin_name),
                    error=str(exc),
                )
                self._absent[str(plugin_name)] = dict(values)
                continue
            if applied:
                self._values[str(plugin_name)] = {
                    key: applied[key] for key in values if key in applied
                }
                prompt_is_stale(self._agent)
        check_lost_limits(self._agent)
        self._persist()
        if data != saved:
            # What was on is saved with the plugin that holds the limits now.
            on = [one["name"] for one in manager.list_plugins() if one.get("enabled")]
            persist_plugin_selection(self._agent, on)

    # ── Internals ───────────────────────────────────────────────

    def _with_limits_at_their_place(self, data: dict[str, Any]) -> dict[str, Any]:
        """``data``, with the limits of plugins that are gone set where KT has them now."""
        if not (lost := getattr(self._agent, "lost_limits", None)):
            return data
        found, moved = dict(data), {}
        were_on, _ = load_plugin_selection(self._agent)
        for name, values in data.items():
            if self._agent.plugins.get_plugin(str(name)) is not None:
                continue
            if name not in were_on and not lost.is_in_config(str(name)):
                continue
            if held := lost.carry(str(name), values):
                del found[name]
                moved |= held
        for name, values in moved.items():
            found[name] = {**values, **(found.get(name) or {})}
        return found

    def _state_key(self) -> str:
        return f"{self._agent.config.name}:{PLUGIN_OPTIONS_STATE_SUFFIX}"

    def _load_private_state(self) -> dict[str, Any]:
        store = getattr(self._agent, "session_store", None)
        key = self._state_key()
        if store is not None:
            try:
                raw = store.state.get(key)
            except (KeyError, TypeError):
                raw = None
            if isinstance(raw, dict):
                return saved_options(self._agent, PLUGIN_OPTIONS_STATE_SUFFIX, raw)
        session = getattr(self._agent, "session", None)
        extra = getattr(session, "extra", None) if session is not None else None
        raw = (
            extra.get(PLUGIN_OPTIONS_STATE_SUFFIX) if isinstance(extra, dict) else None
        )
        return raw if isinstance(raw, dict) else {}

    def _persist(self) -> None:
        """Write the override map to private session state."""
        kept = self.set_in_session()
        store = getattr(self._agent, "session_store", None)
        key = self._state_key()
        if store is not None:
            keep_options(self._agent, store, key, dict(kept))
        session = getattr(self._agent, "session", None)
        extra = getattr(session, "extra", None) if session is not None else None
        if isinstance(extra, dict):
            if kept:
                extra[PLUGIN_OPTIONS_STATE_SUFFIX] = kept
            else:
                extra.pop(PLUGIN_OPTIONS_STATE_SUFFIX, None)
