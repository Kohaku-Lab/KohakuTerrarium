"""The shape of an MCP server in the registry, for everybody who writes one."""

from pydantic import BaseModel

from kohakuterrarium.mcp.transports import MCPTransportName


class MCPServerRequest(BaseModel):
    """Describe a complete MCP server registration."""

    name: str
    transport: MCPTransportName = "stdio"
    command: str = ""
    args: list[str] = []
    env: dict[str, str] = {}
    url: str = ""
    headers: dict[str, str] = {}
    connect_timeout: float | None = None
    cwd: str = ""


class MCPServerPatch(BaseModel):
    """Describe a partial MCP server update.

    Server names are immutable resource identities. Sequence and mapping fields
    replace their existing values in full rather than merging element-wise.
    """

    transport: MCPTransportName | None = None
    command: str | None = None
    args: list[str] | None = None
    env: dict[str, str] | None = None
    url: str | None = None
    headers: dict[str, str] | None = None
    connect_timeout: float | None = None
    cwd: str | None = None


__all__ = ["MCPServerPatch", "MCPServerRequest"]
