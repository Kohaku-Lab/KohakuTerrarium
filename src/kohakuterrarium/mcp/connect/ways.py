"""The ways to reach an MCP server: as a program, over streamable HTTP, over SSE."""

from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium import mcp
from kohakuterrarium.errors import MCPConfigError, MCPError
from kohakuterrarium.mcp.connect.program import ProgramWords, program
from kohakuterrarium.mcp.entry.server import MCPServerConfig
from kohakuterrarium.mcp.transports import normalize_mcp_transport

if TYPE_CHECKING:
    from kohakuterrarium.mcp.diagnose import HandshakeObserver

_WAYS = {
    "stdio": ("stdio",),
    "streamable_http": ("streamable_http", "sse"),
    "sse": ("sse", "streamable_http"),
}
# What a server answers to a request of the protocol it does not speak.
_OTHER_PROTOCOL = frozenset({400, 404, 405, 406, 415})


def ways_of(transport: str) -> tuple[str, ...]:
    """The ways to try for a server: an address may speak either protocol."""
    return _WAYS[normalize_mcp_transport(transport)]


def may_speak_another(error: MCPError) -> bool:
    """Whether a refused handshake may be a matter of the protocol."""
    return getattr(error, "status", None) in _OTHER_PROTOCOL


def open_way(
    way: str,
    config: MCPServerConfig,
    observer: "HandshakeObserver",
    working: Path | None,
    words: ProgramWords | None,
) -> Any:
    """The context manager that gives the streams to talk with the server."""
    if way == "stdio":
        return program(config, working, words)
    if not config.url:
        raise MCPConfigError(
            f"MCP server {config.name}: the {config.transport} transport requires 'url'"
        )
    options = {
        "headers": config.headers or None,
        "httpx_client_factory": observer.client_factory,
    }
    if way == "sse":
        from mcp.client.sse import sse_client

        return sse_client(config.url, **options)
    from mcp.client.streamable_http import streamablehttp_client

    return streamablehttp_client(config.url, auth=mcp.oauth.auth_for(config), **options)


__all__ = ["may_speak_another", "open_way", "ways_of"]
