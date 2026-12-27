"""The MCP servers of one creature: which it has, and changing them for it alone."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.history.selection import persist_mcp_switches
from kohakuterrarium.core.agent.mcp import drop_mcp_tools
from kohakuterrarium.core.config.creature_servers import (
    ADDED,
    SESSION,
    CreatureServer,
    added_here,
    servers_of,
)
from kohakuterrarium.errors import MCPConfigError, NotFoundError
from kohakuterrarium.mcp.entry.server import MCPServerConfig
from kohakuterrarium.mcp.transports import normalize_mcp_transport
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.agent.mcp_start import McpStart

logger = get_logger(__name__)


def _fields_of(entry: dict[str, Any]) -> dict[str, Any]:
    """The fields of a new server that say something; raises for one that cannot be."""
    config = MCPServerConfig.from_entry(entry, expand_env=False)
    if not config.name.strip():
        raise MCPConfigError("Name is required")
    if normalize_mcp_transport(config.transport) == "stdio":
        if not config.command:
            raise MCPConfigError("Command is required for a server that KT starts")
    elif not config.url:
        raise MCPConfigError("An address is required for this server")
    return {name: value for name, value in vars(config).items() if value}


class AgentServersMixin:
    """Which servers an agent has, and turning one on or off, adding and removing it."""

    config: Any
    _mcp_start: "McpStart | None"

    def _init_servers_state(self) -> None:
        # Turned on or off by the user for this creature, against its config.
        self.mcp_switches: dict[str, bool] = {}
        # The meta-tools that its config does not list.
        self.added_mcp_tools: set[str] = set()

    def mcp_servers(self) -> dict[str, CreatureServer]:
        """The servers of this creature by name, those that are off among them."""
        return servers_of(self.config, self.mcp_switches)

    async def set_mcp_server_enabled(self, name: str, enabled: bool) -> None:
        """Turn a server on or off for this creature; it stays so with its session.

        One that is on and could not be connected is tried once more. Raises
        :class:`NotFoundError` for a name it does not have.
        """
        if name not in self.mcp_servers():
            raise NotFoundError(f"Unknown MCP server: {name!r}")
        self.mcp_switches.pop(name, None)
        if self.mcp_servers()[name].enabled != enabled:
            self.mcp_switches[name] = enabled
        persist_mcp_switches(self)
        logger.info("MCP server switched", server=name, enabled=enabled)
        await self._servers_changed(name)

    async def add_mcp_server(self, entry: dict[str, Any]) -> None:
        """Give this creature alone a server; it takes the place of one of that name.

        Raises :class:`MCPConfigError` for an entry that names no program or address.
        """
        fields = _fields_of(entry)
        name = fields["name"]
        self.config.mcp_servers = [*self._without_added(name), {**fields, ADDED: True}]
        if self.mcp_switches.pop(name, None) is not None:
            persist_mcp_switches(self)
        await self._servers_changed(name)

    async def remove_mcp_server(self, name: str) -> None:
        """Take away a server that was added to this creature alone."""
        there = self.mcp_servers().get(name)
        if there is None or there.source != SESSION:
            raise NotFoundError(f"No MCP server {name!r} was added to this creature")
        self.config.mcp_servers = self._without_added(name)
        if self.mcp_switches.pop(name, None) is not None:
            persist_mcp_switches(self)
        await self._servers_changed(name)

    def _without_added(self, name: str) -> list[Any]:
        servers = self.config.mcp_servers or []
        out = [one for one in added_here(servers) if one.get("name") == name]
        return [one for one in servers if one not in out]

    async def _servers_changed(self, name: str) -> None:
        if self._mcp_start is not None:
            await self._mcp_start.look(again=name)

    def drop_unused_mcp_tools(self) -> None:
        """Take away the meta-tools that came by themselves once no server is on."""
        manager = getattr(self, "_mcp_manager", None)
        if any(one.enabled for one in self.mcp_servers().values()):
            return
        if self.added_mcp_tools and not (manager and manager.servers):
            drop_mcp_tools(self)

    def mcp_inventory(self) -> list[dict[str, Any]]:
        """Each server as a module: whence it is, and how it stands now."""
        manager = getattr(self, "_mcp_manager", None)
        return [_as_module(one, manager) for one in self.mcp_servers().values()]


def _as_module(server: CreatureServer, manager: Any) -> dict[str, Any]:
    info = manager.servers.get(server.name) if manager else None
    missing = manager.missing.get(server.name, "") if manager else ""
    status = "off"
    if server.enabled:
        # Before it is tried, which is at the start of the next turn.
        status = "waiting"
        if missing or (info is not None and info.status == "error"):
            status, missing = "failed", missing or info.error
        elif info is not None:
            status = "connected" if info.status == "connected" else "connecting"
    tools = [one["name"] for one in info.tools] if status == "connected" else []
    kind = str(server.entry.get("transport") or "stdio")
    return {
        "type": "mcp",
        "name": server.name,
        "description": "",
        "description_i18n": {},
        "schema": {},
        "options": {},
        "enabled": server.enabled,
        "source": server.source,
        "status": status,
        "error": missing if status == "failed" else "",
        "tools": tools,
        "transport": kind,
    }


__all__ = ["AgentServersMixin"]
