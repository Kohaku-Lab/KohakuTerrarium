"""MCP (Model Context Protocol) client integration.

Provides meta-tools (mcp_list, mcp_call, mcp_list_resources,
mcp_read_resource, mcp_connect, mcp_disconnect) for agents to interact
with external MCP servers. MCP tools are NOT
injected as direct agent tools — the agent calls them through meta-tools.
"""

from importlib import import_module


def __getattr__(name: str):
    """Load the SDK-dependent OAuth module only when requested."""
    if name == "oauth":
        return import_module(".oauth", __name__)
    raise AttributeError(name)
