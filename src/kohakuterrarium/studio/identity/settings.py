"""Generic config settings — show/path/edit for the global config files."""

from pathlib import Path

from kohakuterrarium.llm.profiles.api_keys import _keys_path
from kohakuterrarium.llm.profiles.backends import _profiles_path
from kohakuterrarium.studio.identity.mcp.servers import mcp_config_path
from kohakuterrarium.studio.identity.ui_prefs import ui_prefs_path
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.editor import edit_file


def config_paths() -> dict[str, Path]:
    """Return the config-key to path mapping the live read/write paths use."""
    return {
        "home": config_dir(),
        "llm_profiles": _profiles_path(),
        "api_keys": _keys_path(),
        "mcp_servers": mcp_config_path(),
        "ui_prefs": ui_prefs_path(),
    }


def show_paths(title: str = "KohakuTerrarium config paths") -> int:
    """Print all configured paths and return the CLI exit code."""
    paths = config_paths()
    print(title)
    for name, path in paths.items():
        print(f"  {name:<12} {path}")
    return 0


def show_path(name: str | None) -> int:
    """Print one named path, or all paths when no name is supplied."""
    paths = config_paths()
    if not name:
        return show_paths()
    path = paths.get(name)
    if not path:
        print(f"Unknown config path key: {name}")
        print(f"Available: {', '.join(paths.keys())}")
        return 1
    print(path)
    return 0


def edit_config(name: str | None) -> int:
    """Open a named config file in the user's editor, defaulting to LLM profiles."""
    paths = config_paths()
    key = name or "llm_profiles"
    path = paths.get(key)
    if not path:
        print(f"Unknown config target: {key}")
        print(f"Available: {', '.join(paths.keys())}")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)
    return edit_file(path)
