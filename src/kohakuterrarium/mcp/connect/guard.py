"""The rules of a creature's guards for its MCP servers."""

import os
import shutil
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.connect.program import server_environment
from kohakuterrarium.mcp.entry.server import MCPServerConfig
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.utils.policies import host_switched_at

_PORTS = {"http": 80, "https": 443}


class ServerGuard:
    """Asks the runtime services of the creature's plugins, as they are now."""

    def __init__(self, services: Mapping[str, Any]) -> None:
        self._programs = services.get("subprocess_runner")
        self._hosts = services.get("network_policy")

    def program(self, config: MCPServerConfig, folder: Path | None) -> MCPServerConfig:
        """``config`` as its program may start now; itself where nothing holds it.

        Raises :class:`MCPConfigError` for one that may not run, and
        ``FileNotFoundError`` for one that is not there.
        """
        confined = getattr(self._programs, "confined", None)
        if confined is None or not config.command:
            return config
        argv = [config.command, *config.args]
        try:
            held = confined(argv, folder)
        except PluginBlockError as exc:
            raise MCPConfigError(f"MCP server {config.name}: {exc}") from exc
        if held == argv:
            return config
        path = server_environment(config.env).get("PATH")
        if os.path.basename(argv[0]) == argv[0] and not shutil.which(
            argv[0], path=path
        ):
            raise FileNotFoundError(argv[0])
        return replace(config, command=held[0], args=held[1:])

    def address(self, server: str, url: str) -> None:
        """Raises :class:`MCPConfigError` for an address that may not be reached."""
        if self._hosts is None or not url:
            return
        try:
            parts = urlsplit(url)
            host, port = parts.hostname or "", parts.port or _PORTS.get(parts.scheme, 0)
        except ValueError:
            return
        if reason := self._hosts.check(host, port):
            reason += host_switched_at(reason)
            raise MCPConfigError(
                f"MCP server {server}: SandboxViolation[network]: {reason}"
            )


def unguarded() -> ServerGuard:
    """No rules."""
    return ServerGuard({})


def touches_of(config: MCPServerConfig | None) -> list[tuple[str, Any]]:
    """What a call to the server reaches, as :meth:`BaseTool.touches` says it."""
    if config is None:
        return []
    if config.command:
        return [("command", [config.command, *config.args])]
    return [("url", config.url)] if config.url else []


__all__ = ["ServerGuard", "touches_of", "unguarded"]
