"""Persist runtime model / plugin / tool selections and prompt edits for resume.

``switch_model`` and plugin toggles are pure in-memory operations today;
a resumed agent rebuilds its LLM and plugin manager from config and falls
back to the defaults. These helpers snapshot the selections into private
session state (the same ``store.state["{agent}:*"]`` surface used by
``NativeToolOptions``) and re-apply them during resume. Restores are
best-effort: an invalid or vanished profile/plugin name silently keeps
the default rather than failing the resume.
"""

import json
from typing import Any

from kohakuterrarium.builtins.plugin_catalog import (
    NEW_SINCE_2,
    ON_SINCE_3,
    ONCE_OPT_IN,
    default_on,
)
from kohakuterrarium.core.agent.notes.limits import check_lost_limits
from kohakuterrarium.core.config.settings import (
    KEY_CHOICE_STATE_KEY,
    MODEL_SELECTION_STATE_KEY,
    STARTED_WITH_STATE_KEY,
    keep_setting,
)
from kohakuterrarium.errors import ProviderMissingError
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_vouch = deferred("kohakuterrarium.session.own.parts:vouch")

PLUGIN_SELECTION_STATE_KEY = "plugin_selection"
PLUGIN_OPTIONS_STATE_SUFFIX = "plugin_options"
# Every plugin there was when the selection was saved, on or off.
PLUGINS_KNOWN_STATE_KEY = "plugins_known"
# Those of the enabled ones that nobody chose: they are on by default.
PLUGINS_BY_DEFAULT_STATE_KEY = "plugins_by_default"
# Those that a new creature had on by default then, chosen or turned off here or not.
PLUGINS_DEFAULT_ON_STATE_KEY = "plugins_default_on"
# Those that a user turned off in this conversation.
PLUGINS_OFF_BY_HAND_STATE_KEY = "plugins_off_by_hand"
TOOL_SELECTION_STATE_KEY = "disabled_tools"
MCP_SWITCHES_STATE_KEY = "mcp_switches"
PROMPT_EDITS_STATE_KEY = "prompt_edits"


def _store_of(agent: Any, store: Any | None = None) -> Any | None:
    """Resolve the session store: an explicit store wins, else the agent's.

    Resume calls restore before ``attach_session_store``, so callers must
    be able to pass the store being restored from explicitly.
    """
    if store is not None:
        return store
    return getattr(agent, "session_store", None)


def _state_key(agent: Any, suffix: str) -> str | None:
    config = getattr(agent, "config", None)
    name = getattr(config, "name", None)
    return f"{name}:{suffix}" if name else None


def persist_model_selection(agent: Any, selector: str) -> None:
    """Snapshot the model selector so resume can restore it."""
    store = _store_of(agent)
    key = _state_key(agent, MODEL_SELECTION_STATE_KEY)
    if store is None or key is None:
        return
    try:
        keep_setting(store, key, str(selector))
    except Exception:  # pragma: no cover - persistence must never break a switch
        logger.warning("model selection persist skipped", exc_info=True)


def forget_model_selection(agent: Any) -> None:
    """Have a resume build the agent with the model of its config, or the default one."""
    store = _store_of(agent)
    if store is None:
        return
    for suffix in (MODEL_SELECTION_STATE_KEY, STARTED_WITH_STATE_KEY):
        keep_setting(store, _state_key(agent, suffix), "")


def persist_key_choice(agent: Any, choice: dict[str, str]) -> None:
    """Snapshot which key of its provider the user chose; empty for none."""
    store = _store_of(agent)
    key = _state_key(agent, KEY_CHOICE_STATE_KEY)
    if store is None or key is None:
        return
    try:
        keep_setting(store, key, json.dumps(choice))
    except Exception:  # pragma: no cover - persistence must never break a choice
        logger.warning("choice of a key not saved", exc_info=True)


def restore_key_choice(agent: Any, store: Any | None = None) -> None:
    """Give a rebuilt agent the key that the user chose for its conversation."""
    store = _store_of(agent, store)
    key = _state_key(agent, KEY_CHOICE_STATE_KEY)
    raw = store.state.get(key) if store is not None and key is not None else None
    if not raw or not hasattr(agent, "key_choice"):
        return
    try:
        saved = json.loads(str(raw))
    except ValueError:
        logger.warning("unusable choice of a key ignored", exc_info=True)
        return
    if isinstance(saved, dict):
        agent.key_choice = {str(name): str(value) for name, value in saved.items()}
        agent.follow_key_choice()


def persist_plugin_selection(agent: Any, enabled_names: list[str]) -> None:
    """Snapshot the currently enabled plugin names, and which there were to choose from."""
    store = _store_of(agent)
    key = _state_key(agent, PLUGIN_SELECTION_STATE_KEY)
    if store is None or key is None:
        return
    try:
        manager = getattr(agent, "plugins", None)
        if manager is not None:
            known = sorted(p["name"] for p in manager.list_plugins())
            store.state[_state_key(agent, PLUGINS_KNOWN_STATE_KEY)] = json.dumps(known)
            by_default = json.dumps(sorted(manager.default_on_names()))
            store.state[_state_key(agent, PLUGINS_BY_DEFAULT_STATE_KEY)] = by_default
            by_hand = json.dumps(sorted(manager.off_by_hand()))
            store.state[_state_key(agent, PLUGINS_OFF_BY_HAND_STATE_KEY)] = by_hand
            usual = json.dumps(sorted(default_on()))
            store.state[_state_key(agent, PLUGINS_DEFAULT_ON_STATE_KEY)] = usual
            if (left := getattr(agent, "left_out", None)) is not None:
                enabled_names, off = left.guards.chosen(agent, enabled_names)
                _vouch(store, off, limited=limits_of(agent) is not None)
        keep_setting(store, key, json.dumps(sorted(enabled_names)))
    except Exception:  # pragma: no cover - persistence must never break a toggle
        logger.warning("plugin selection persist skipped", exc_info=True)


def persist_tool_selection(agent: Any, disabled_names: list[str]) -> None:
    """Snapshot the turned-off tool names."""
    store = _store_of(agent)
    key = _state_key(agent, TOOL_SELECTION_STATE_KEY)
    if store is None or key is None:
        return
    try:
        keep_setting(store, key, json.dumps(sorted(disabled_names)))
    except Exception:  # pragma: no cover - persistence must never break a toggle
        logger.warning("tool selection persist skipped", exc_info=True)


def persist_mcp_switches(agent: Any) -> None:
    """Snapshot which MCP servers the user turned off or on for this creature."""
    store = _store_of(agent)
    key = _state_key(agent, MCP_SWITCHES_STATE_KEY)
    if store is None or key is None:
        return
    try:
        keep_setting(store, key, json.dumps(agent.mcp_switches, sort_keys=True))
    except Exception:  # pragma: no cover - persistence must never break a toggle
        logger.warning("switches of MCP servers not saved", exc_info=True)


def restore_mcp_switches(agent: Any, store: Any | None = None) -> None:
    """Give a rebuilt agent the switches of its MCP servers."""
    store = _store_of(agent, store)
    key = _state_key(agent, MCP_SWITCHES_STATE_KEY)
    raw = store.state.get(key) if store is not None and key is not None else None
    if not raw:
        return
    try:
        saved = json.loads(str(raw))
    except ValueError:
        logger.warning("unusable switches of MCP servers ignored", exc_info=True)
        return
    if isinstance(saved, dict):
        agent.mcp_switches = {
            str(name): on for name, on in saved.items() if isinstance(on, bool)
        }
        agent.drop_unused_mcp_tools()


def persist_prompt_edits(agent: Any) -> None:
    """Snapshot the owner's system prompt replacement and additions."""
    store = _store_of(agent)
    key = _state_key(agent, PROMPT_EDITS_STATE_KEY)
    if store is None or key is None:
        return
    edits = {
        "replaced": agent._system_prompt_override,
        "added": list(agent._system_prompt_appends),
    }
    try:
        keep_setting(store, key, json.dumps(edits))
    except Exception:  # pragma: no cover - persistence must never break an edit
        logger.warning("prompt edits persist skipped", exc_info=True)


def restore_prompt_edits(agent: Any, store: Any | None = None) -> None:
    """Give a rebuilt agent the prompt edits its session was saved with."""
    store = _store_of(agent, store)
    key = _state_key(agent, PROMPT_EDITS_STATE_KEY)
    raw = store.state.get(key) if store is not None and key is not None else None
    if not raw:
        return
    try:
        edits = json.loads(str(raw))
        replaced, added = edits["replaced"], edits["added"]
    except (KeyError, TypeError, ValueError):
        logger.warning("unusable prompt edits ignored", exc_info=True)
        return
    agent._system_prompt_override = replaced if isinstance(replaced, str) else None
    agent._system_prompt_appends = [
        text
        for text in (added if isinstance(added, list) else [])
        if isinstance(text, str)
    ]


def track_plugin_selection(agent: Any) -> None:
    """Persist ``agent``'s enabled plugin set whenever any path toggles it."""
    pm = getattr(agent, "plugins", None)
    setter = getattr(pm, "set_selection_change_callback", None)
    if not callable(setter):
        return

    def persist() -> None:
        enabled = [p["name"] for p in pm.list_plugins() if p.get("enabled")]
        persist_plugin_selection(agent, enabled)

    setter(persist)


def load_model_selection(agent: Any, store: Any | None = None) -> str | None:
    store = _store_of(agent, store)
    key = _state_key(agent, MODEL_SELECTION_STATE_KEY)
    if store is None or key is None:
        return None
    raw = store.state.get(key)
    return str(raw) if raw else None


def load_plugin_selection(
    agent: Any, store: Any | None = None
) -> tuple[list[str], bool]:
    """Return ``(enabled_names, snapshot_ok)``.

    ``snapshot_ok`` is False when the snapshot is absent or malformed, so
    callers can keep config defaults instead of treating a corrupted key
    as an explicit empty set.
    """
    return _load_name_list(agent, store, PLUGIN_SELECTION_STATE_KEY)


def load_tool_selection(agent: Any, store: Any | None = None) -> tuple[list[str], bool]:
    """Return ``(disabled_tool_names, snapshot_ok)``, like :func:`load_plugin_selection`."""
    return _load_name_list(agent, store, TOOL_SELECTION_STATE_KEY)


def _load_name_list(
    agent: Any, store: Any | None, suffix: str
) -> tuple[list[str], bool]:
    store = _store_of(agent, store)
    key = _state_key(agent, suffix)
    if store is None or key is None or key not in store.state:
        return [], False
    raw = store.state.get(key)
    if raw is None or raw == "":
        # A blank value is an absent snapshot, not an explicit empty set.
        return [], False
    try:
        parsed = json.loads(str(raw))
    except (TypeError, ValueError):
        return [], False
    if not isinstance(parsed, list):
        return [], False
    return [p for p in parsed if isinstance(p, str)], True


def restore_selections(
    agent: Any, store: Any | None = None, *, keep_model: bool = False
) -> tuple[str, str] | None:
    """Re-apply persisted model / tool / plugin selections on resume.

    Called after the conversation, scratchpad, and native-tool-option
    state have been restored. ``store`` may be passed explicitly because
    resume calls this before ``attach_session_store``. The restores are
    best-effort: ``switch_model`` validates the profile, a model whose provider
    is gone stays chosen and waits for it, plugin toggles
    tolerate names that no longer exist, and turned-off tool names stay off
    even before their tool is registered. ``keep_model`` leaves the model as it
    is: whoever resumes the session chose it.

    Returns a chosen model that cannot be used, and why.
    """
    unusable = None
    selector = "" if keep_model else load_model_selection(agent, store)
    if selector:
        switch = getattr(agent, "switch_model", None)
        if callable(switch):
            try:
                switch(selector)
            except ProviderMissingError as exc:
                logger.warning(
                    "model of the session unusable", selector=selector, error=str(exc)
                )
                unusable = selector, str(exc)
                wait = getattr(agent, "wait_for_model", None)
                if callable(wait):
                    wait(selector, str(exc))
            except Exception as exc:
                logger.warning(
                    "stale model selection ignored",
                    selector=selector,
                    exc_info=True,
                )
                unusable = selector, str(exc)

    restore_key_choice(agent, store)
    disabled_tools, tools_ok = load_tool_selection(agent, store)
    restore_tools = getattr(agent, "restore_disabled_tools", None)
    if tools_ok and callable(restore_tools):
        restore_tools(disabled_tools)

    restore_mcp_switches(agent, store)
    restore_plugin_selection(agent, store)
    check_lost_limits(agent)
    return unusable


def restore_plugin_selection(agent: Any, store: Any | None = None) -> None:
    """Have the plugins on and off as the session was saved with.

    A guard of a session from elsewhere stays on, see :mod:`~core.agent.held_guards`.
    """
    enabled, snapshot_ok = load_plugin_selection(agent, store)
    pm = getattr(agent, "plugins", None)
    if pm is None or not hasattr(pm, "enable") or not hasattr(pm, "disable"):
        return
    guards = getattr(getattr(agent, "left_out", None), "guards", None)
    if guards is not None:
        guards.stand_as_new(agent, enabled)
    if snapshot_ok:
        _align(agent, store, pm, enabled, guards)
    if lost := getattr(agent, "lost_limits", None):
        options = _saved_options(agent, _store_of(agent, store))
        lost.of_session(options, enabled if snapshot_ok else None)
    if guards is not None:
        guards.restored(agent)


def _saved_options(agent: Any, store: Any) -> dict[str, Any]:
    key = _state_key(agent, PLUGIN_OPTIONS_STATE_SUFFIX)
    if store is None or key is None or key not in store.state:
        return {}
    saved = store.state.get(key)
    return saved if isinstance(saved, dict) else {}


def _align(agent: Any, store: Any, pm: Any, enabled: list[str], guards: Any) -> None:
    """Align the manager to the saved set: enable the plugins that were on, and disable
    those the user had turned off, which their config has on again.

    An empty set means that the user disabled everything; one that was never saved, or
    cannot be read, leaves the config as it is and does not come here.
    """
    persisted = set(enabled)
    current = {p.get("name") for p in pm.list_plugins() if p.get("enabled")}
    by_default, told = _load_name_list(agent, store, PLUGINS_BY_DEFAULT_STATE_KEY)
    chosen = persisted - set(by_default) if told else persisted & ONCE_OPT_IN
    for name in sorted((persisted - current) | (chosen & current)):
        if pm.get_plugin(name) is None:
            continue
        try:
            pm.enable(name, by_hand=False)
        except Exception:
            logger.warning(
                "stale plugin selection ignored",
                plugin_name=name,
                exc_info=True,
            )
    by_hand, _ = _load_name_list(agent, store, PLUGINS_OFF_BY_HAND_STATE_KEY)
    pm.know_off_by_hand(by_hand)
    known, known_ok = _load_name_list(agent, store, PLUGINS_KNOWN_STATE_KEY)
    came_later = current - set(known) if known_ok else set(NEW_SINCE_2)
    if not told:
        came_later |= ONCE_OPT_IN
    usual, usual_ok = _load_name_list(agent, store, PLUGINS_DEFAULT_ON_STATE_KEY)
    came_later |= default_on() - set(usual) if usual_ok else ON_SINCE_3
    for name in sorted(current - persisted - came_later):
        plugin = pm.get_plugin(name)
        if plugin is None or (guards is not None and guards.stays_on(plugin)):
            continue
        try:
            pm.disable(name, by_hand=False)
        except Exception:
            logger.warning(
                "stale plugin selection ignored",
                plugin_name=name,
                exc_info=True,
            )
