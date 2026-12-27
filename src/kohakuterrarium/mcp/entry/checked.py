"""A new MCP server as it is kept: checked, without what says nothing."""

from typing import Any

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.entry.server import MCPServerConfig
from kohakuterrarium.mcp.transports import normalize_mcp_transport


def checked_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """The fields of a server that say something, and that it is off when it is.

    Raises :class:`MCPConfigError` for one that names no program or address.
    """
    config = MCPServerConfig.from_entry(entry, expand_env=False)
    if not config.name.strip():
        raise MCPConfigError("Name is required")
    if normalize_mcp_transport(config.transport) == "stdio":
        if not config.command:
            raise MCPConfigError("Command is required for a server that KT starts")
    elif not config.url:
        raise MCPConfigError("An address is required for this server")
    off = {"enabled": False} if entry.get("enabled") is False else {}
    return {**{name: value for name, value in vars(config).items() if value}, **off}


__all__ = ["checked_entry"]
