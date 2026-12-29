"""Global MCP server registry shared by config assembly and the identity surface.

The registry file lives at ``config_dir() / "mcp_servers.yaml"``. Keeping the
reader here (instead of under ``studio``) lets the core config assembler merge
global servers into creature configs without crossing the core -> studio
dependency boundary.
"""

from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.core.config.mcp_shapes import server_entries
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import open_to_read
from kohakuterrarium.utils.file.computer import why_unreadable
from kohakuterrarium.utils.file.look import state_of
from kohakuterrarium.utils.file.private import restrict_to_owner
from kohakuterrarium.utils.moved import follow


def mcp_config_path() -> Path:
    """Return the global MCP registry path for the current config dir."""
    return config_dir() / "mcp_servers.yaml"


def mcp_registry_stamp() -> tuple[Any, ...]:
    """What tells one state of the shared servers from another."""
    try:
        found = mcp_config_path().stat()
    except OSError:
        return ()
    return state_of(found)


def load_global_mcp_servers() -> list[dict[str, Any]]:
    """Load the global registry, returning an empty list on any read error."""
    try:
        return read_global_mcp_servers()
    except ConfigError:
        return []


def read_global_mcp_servers() -> list[dict[str, Any]]:
    """The global registry; raises ``ConfigError`` for a file that cannot be read.

    Folders and programs in it are where they are now, also after KT was moved.
    """
    path = mcp_config_path()
    if not path.exists():
        return []
    restrict_to_owner(path)
    try:
        with open_to_read(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except FileNotFoundError:
        return []
    except (OSError, yaml.YAMLError, ValueError) as exc:
        raise ConfigError(why_unreadable(path, exc)) from exc
    entries = server_entries(data or [])
    if entries is None:
        raise ConfigError(f"Cannot read {path.name}: it is not a list of servers.")
    return follow(entries)
