"""The settings of a creature that its session keeps, and their place in a copy of it."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.session.store.identity import CACHE_KEY

# The model picked last, and the one named when the creature was started.
MODEL_SELECTION_STATE_KEY = "model_selection"
KEY_CHOICE_STATE_KEY = "key_choice"
STARTED_WITH_STATE_KEY = "llm_profile"

# The end of the key ``<creature>:<setting>`` in the state of a session.
SETTINGS = (
    MODEL_SELECTION_STATE_KEY,
    KEY_CHOICE_STATE_KEY,
    STARTED_WITH_STATE_KEY,
    "plugin_selection",
    "plugins_known",
    "plugins_by_default",
    "plugins_default_on",
    "plugins_off_by_hand",
    "disabled_tools",
    "mcp_switches",
    "prompt_edits",
    "native_tool_options",
    "tool_options",
    "plugin_options",
    CACHE_KEY,
)

# Those of them that hold the options of tools and plugins.
OPTION_ROWS = ("native_tool_options", "tool_options", "plugin_options")


def keep_setting(store: Any, key: str, value: Any) -> None:
    """Write one setting into the session, and tell who follows it."""
    store.state[key] = value
    tell = getattr(store, "tell_choice", None)
    if tell is not None:
        tell()


def saved_settings(store: Any) -> dict[str, dict[str, Any]]:
    """The saved settings of each creature of a session, for a copy of its log."""
    found = {
        name: {
            setting: value
            for setting in SETTINGS
            if (value := store.state.get(f"{name}:{setting}")) is not None
        }
        for name in store.meta.get("agents") or ()
    }
    return {name: settings for name, settings in found.items() if settings}


def keep_settings(store: Any, saved: Any) -> None:
    """Write into a copy what :func:`saved_settings` told of the original."""
    if not isinstance(saved, Mapping):
        return
    for name, settings in saved.items():
        if not isinstance(settings, Mapping):
            continue
        for setting in SETTINGS:
            if setting in settings:
                store.state[f"{name}:{setting}"] = settings[setting]


__all__ = ["OPTION_ROWS", "SETTINGS", "keep_setting", "keep_settings", "saved_settings"]
