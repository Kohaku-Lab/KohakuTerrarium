"""Where the global config files are."""

from pathlib import Path

from kohakuterrarium.llm.profiles.secret_store import keys_path
from kohakuterrarium.llm.profiles.backends import _profiles_path
from kohakuterrarium.studio.identity.mcp.servers import mcp_config_path
from kohakuterrarium.studio.identity.ui_prefs import ui_prefs_path
from kohakuterrarium.utils.config_dir import config_dir


def config_paths() -> dict[str, Path]:
    """Return the config-key to path mapping the live read/write paths use."""
    return {
        "home": config_dir(),
        "llm_profiles": _profiles_path(),
        "api_keys": keys_path(),
        "mcp_servers": mcp_config_path(),
        "ui_prefs": ui_prefs_path(),
    }
