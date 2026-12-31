"""Per-agent runtime overrides for provider-native tool options.

Manage session-scoped option overrides for provider-native tools.

Overrides update registered tools in place so subsequent provider requests see
them without rebuilding the agent. Session state is canonical; legacy
scratchpad values are migrated when applied.
"""

import json
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.notes.missing_keys import saved_options
from kohakuterrarium.core.config.foreign.left_out import keep_options
from kohakuterrarium.core.tools.native_validation import validate_native_tool_options
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent

logger = get_logger(__name__)

NATIVE_TOOL_OPTIONS_KEY = "__native_tool_options__"
NATIVE_TOOL_OPTIONS_STATE_SUFFIX = "native_tool_options"


class NativeToolOptions:
    """Session-wise option-override controller for provider-native tools."""

    def __init__(self, agent: "Agent") -> None:
        self._agent = agent
        self._values: dict[str, dict[str, Any]] = {}
        # Saved for tools that are not here now, or do not take them.
        self._absent: dict[str, dict[str, Any]] = {}

    def get(self, tool_name: str) -> dict[str, Any]:
        """Return the current overrides for ``tool_name`` (copy)."""
        return dict(self._values.get(tool_name, {}))

    def list(self) -> dict[str, dict[str, Any]]:
        """Return a deep copy of every overridden tool's options."""
        return {tool: dict(opts) for tool, opts in self._values.items()}

    def set_in_session(self) -> dict[str, dict[str, Any]]:
        """Every option that was set for the running creature, also of a tool that is not
        here now."""
        return {**self._absent, **self._values}

    def set(self, tool_name: str, values: dict[str, Any]) -> dict[str, Any]:
        """Patch-merge the override dict for one provider-native tool.

        Semantics:

        * **Empty dict** ``{}`` — explicit reset. Clears the tool's
          override; the tool reverts to constructor defaults. This
          is what ``/tool_options <tool> --reset`` relies on, and
          how callers wipe a tool's overrides.
        * **Non-empty dict** — partial PATCH-style merge:
            - Keys present in ``values`` are merged into the
              existing override map; cleaned values overwrite any
              prior override for those keys.
            - Keys absent from ``values`` are left alone (the
              prior override survives). This fixes the multi-step
              edit flow where the studio modules panel only sends
              the fields the user just changed.
            - ``{"<key>": None}`` deletes that one key.

        Returns the **full** post-merge override dict for the tool.
        """
        incoming = values or {}
        # An empty mapping is reserved for explicit reset, not partial update.
        if not incoming:
            self._values.pop(tool_name, None)
            self._absent.pop(tool_name, None)
            self._refresh_in_registry(tool_name, {})
            self._persist()
            return {}

        existing = dict(self._values.get(tool_name, {}))
        for key, val in incoming.items():
            if val is None:
                existing.pop(key, None)
            else:
                existing[key] = val
        # Validation runs against the merged map so cross-field
        # constraints still apply.
        cleaned = self._validate(tool_name, existing)
        if cleaned:
            self._values[tool_name] = cleaned
        else:
            self._values.pop(tool_name, None)
        self._absent.pop(tool_name, None)
        self._refresh_in_registry(tool_name, cleaned)
        self._persist()
        return cleaned

    def apply(self) -> None:
        """Load persisted overrides, migrate legacy state, and update tools.

        Those that no tool takes now stay saved for the next time.
        """
        data = self._load_private_state()
        legacy = self._load_legacy_scratchpad()
        if legacy:
            data.update(legacy)
            scratchpad = self._scratchpad()
            if scratchpad is not None:
                scratchpad.delete(NATIVE_TOOL_OPTIONS_KEY)
        if not isinstance(data, dict):
            return
        self._absent.clear()
        for tool_name, values in data.items():
            if not isinstance(values, dict):
                continue
            try:
                cleaned = self._validate(str(tool_name), values)
            except ValueError as exc:
                logger.warning(
                    "native_tool_options_invalid_on_apply",
                    agent_name=getattr(self._agent.config, "name", ""),
                    tool_name=str(tool_name),
                    error=str(exc),
                )
                self._absent[str(tool_name)] = dict(values)
                continue
            if not cleaned:
                continue
            self._values[str(tool_name)] = cleaned
            self._refresh_in_registry(str(tool_name), cleaned)
        self._persist()

    def _validate(self, tool_name: str, values: dict[str, Any]) -> dict[str, Any]:
        registry = getattr(self._agent, "registry", None)
        tool = registry.get_tool(tool_name) if registry is not None else None
        if tool is None or not getattr(tool, "is_provider_native", False):
            raise ValueError(f"Unknown provider-native tool: {tool_name}")
        schema_fn = getattr(type(tool), "provider_native_option_schema", None)
        schema = schema_fn() if callable(schema_fn) else {}
        return validate_native_tool_options(tool_name, values or {}, schema or {})

    def _scratchpad(self) -> Any:
        """Resolve the session scratchpad, or ``None`` when not attached."""
        agent = self._agent
        session = getattr(agent, "_explicit_session", None) or getattr(
            agent, "session", None
        )
        return getattr(session, "scratchpad", None) if session else None

    def _refresh_in_registry(self, tool_name: str, values: dict[str, Any]) -> None:
        """Update the tool's ``ToolConfig.extra`` and re-resolve fields."""
        registry = getattr(self._agent, "registry", None)
        if registry is None:
            return
        tool = registry.get_tool(tool_name)
        if tool is None or not getattr(tool, "is_provider_native", False):
            return
        cfg = getattr(tool, "config", None)
        if cfg is None:
            return
        cfg.extra = dict(values or {})
        refresh = getattr(tool, "refresh_native_options", None)
        if callable(refresh):
            refresh()

    def _state_key(self) -> str:
        return f"{self._agent.config.name}:{NATIVE_TOOL_OPTIONS_STATE_SUFFIX}"

    def _load_private_state(self) -> dict[str, Any]:
        store = getattr(self._agent, "session_store", None)
        key = self._state_key()
        if store is not None:
            try:
                raw = store.state.get(key)
            except (KeyError, TypeError):
                raw = None
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except ValueError:
                    return {}
                raw = raw if isinstance(raw, dict) else {}
            if isinstance(raw, dict):
                return saved_options(self._agent, NATIVE_TOOL_OPTIONS_STATE_SUFFIX, raw)
        session = getattr(self._agent, "session", None)
        extra = getattr(session, "extra", None) if session is not None else None
        raw = (
            extra.get(NATIVE_TOOL_OPTIONS_STATE_SUFFIX)
            if isinstance(extra, dict)
            else None
        )
        return raw if isinstance(raw, dict) else {}

    def _load_legacy_scratchpad(self) -> dict[str, Any]:
        scratchpad = self._scratchpad()
        if scratchpad is None:
            return {}
        raw = scratchpad.get(NATIVE_TOOL_OPTIONS_KEY)
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            logger.warning(
                "native_tool_options_parse_failed",
                agent_name=getattr(self._agent.config, "name", ""),
                raw=str(raw)[:120],
            )
            return {}
        if not isinstance(data, dict):
            return {}
        return saved_options(self._agent, NATIVE_TOOL_OPTIONS_STATE_SUFFIX, data)

    def _persist(self) -> None:
        """Write the override map to private session state.

        ``session_store`` / ``session.extra`` are the canonical storage
        locations. The reserved scratchpad key is kept as a compatibility
        mirror when no canonical session storage is attached so lightweight
        programmatic/test agents still observe the legacy persistence surface.
        """
        kept = self.set_in_session()
        store = getattr(self._agent, "session_store", None)
        key = self._state_key()
        wrote_canonical = False
        if store is not None:
            keep_options(self._agent, store, key, dict(kept))
            wrote_canonical = True
        session = getattr(self._agent, "session", None)
        extra = getattr(session, "extra", None) if session is not None else None
        if isinstance(extra, dict):
            if kept:
                extra[NATIVE_TOOL_OPTIONS_STATE_SUFFIX] = dict(kept)
            else:
                extra.pop(NATIVE_TOOL_OPTIONS_STATE_SUFFIX, None)
            wrote_canonical = True
        scratchpad = self._scratchpad()
        if scratchpad is None:
            return
        if wrote_canonical or not kept:
            scratchpad.delete(NATIVE_TOOL_OPTIONS_KEY)
            return
        scratchpad.set(NATIVE_TOOL_OPTIONS_KEY, json.dumps(kept))
