"""The MCP servers of one creature: which it has, and changing them for it alone."""

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.history.selection import persist_mcp_switches
from kohakuterrarium.core.agent.mcp import drop_mcp_tools
from kohakuterrarium.core.config.creature_servers import (
    ADDED,
    CREATURE,
    CreatureServer,
    of_session,
    plain,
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


def _is_own(entry: Any) -> bool:
    return isinstance(entry, dict) and entry.get(ADDED) == CREATURE


class AgentServersMixin:
    """Which servers an agent has, and turning one on or off, adding and removing it."""

    config: Any
    _mcp_start: "McpStart | None"

    def _init_servers_state(self) -> None:
        # Turned on or off by the user for this creature, against its config.
        self.mcp_switches: dict[str, bool] = {}
        # The meta-tools that its config does not list.
        self.added_mcp_tools: set[str] = set()
        # The servers of the project it works in, and who reads them (blocking).
        self.project_servers: list[Any] = []
        self.read_project_servers: Callable[[], list[Any]] | None = None

    def mcp_servers(self) -> dict[str, CreatureServer]:
        """The servers of this creature by name, those that are off among them."""
        return servers_of(self.config, self.mcp_switches, self.project_servers)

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
        await self.look_for_mcp_servers(name)

    def check_mcp_server(self, entry: dict[str, Any]) -> dict[str, Any]:
        """The fields of a new server; raises :class:`MCPConfigError` for one that names
        no program or address."""
        return _fields_of(entry)

    async def add_mcp_server(self, entry: dict[str, Any]) -> None:
        """Give this creature alone a server; it takes the place of one of that name."""
        mine = {**_fields_of(entry), ADDED: CREATURE}
        self.config.mcp_servers = [*self._without_own(mine["name"]), mine]
        await self.look_for_mcp_servers(mine["name"])

    async def remove_mcp_server(self, name: str) -> None:
        """Take away a server that this creature alone was given."""
        left = self._without_own(name)
        if len(left) == len(self.config.mcp_servers or ()):
            raise NotFoundError(f"No MCP server {name!r} was added to this creature")
        self.config.mcp_servers = left
        await self.look_for_mcp_servers(name)

    def take_session_servers(
        self, entries: list[Any], lost: Iterable[Any] = ()
    ) -> None:
        """Have the servers of the session. Those that are ``lost`` for it stay with this
        creature. The next turn connects them."""
        listed = self.config.mcp_servers or []
        held = of_session(listed)
        kept = [one for one in listed if one not in held]
        own = {one.get("name") for one in kept if _is_own(one)}
        kept += [
            {**plain(one), ADDED: CREATURE} for one in lost if one["name"] not in own
        ]
        self.config.mcp_servers = [*kept, *entries]

    def _without_own(self, name: str) -> list[Any]:
        listed = self.config.mcp_servers or []
        return [one for one in listed if not (_is_own(one) and one["name"] == name)]

    def forget_mcp_switch(self, name: str) -> None:
        """Forget that this creature has the server ``name`` off or on."""
        if self.mcp_switches.pop(name, None) is not None:
            persist_mcp_switches(self)

    async def look_for_mcp_servers(self, name: str = "") -> None:
        """Have the servers it should have; ``name`` is tried again if it failed."""
        if self._mcp_start is not None:
            await self._mcp_start.look(again=name)

    async def learn_mcp_servers(self) -> None:
        """Know what was changed elsewhere for the project or for every creature."""
        if self._mcp_start is not None:
            await self._mcp_start.learn()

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
