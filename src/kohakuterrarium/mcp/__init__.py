"""MCP (Model Context Protocol) client integration.

Provides meta-tools (mcp_list, mcp_call, mcp_list_resources,
mcp_read_resource, mcp_connect, mcp_disconnect) for agents to interact
with external MCP servers. MCP tools are NOT
injected as direct agent tools — the agent calls them through meta-tools.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "MCPClientManager": "kohakuterrarium.mcp.client",
    "MCPServerConfig": "kohakuterrarium.mcp.client",
    "MCPServerInfo": "kohakuterrarium.mcp.client",
    "oauth": "kohakuterrarium.mcp.oauth",
}

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)

__all__ = list(_EXPORTS)
