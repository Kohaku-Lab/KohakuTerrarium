"""What it means when an MCP server cannot be used."""

from kohakuterrarium.errors import (
    MCPCommandNotFoundError,
    MCPConfigError,
    MCPConnectionError,
    MCPTimeoutError,
)
from kohakuterrarium.launcher.outside.told import way_of
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.outside.refused import refusal_by
from kohakuterrarium.utils.refusal import MCP, Refusal

sdk = deferred_module("kohakuterrarium.mcp.sdk")


def refusal_of_server(name: str, exc: BaseException) -> Refusal | None:
    """Why the server ``name`` could not be connected or asked; None when unknown."""
    service = f"{name}{MCP}"
    cause = exc.__cause__
    if isinstance(exc, MCPConfigError) or not isinstance(exc, MCPConnectionError):
        return None
    status = exc.status
    if isinstance(exc, MCPCommandNotFoundError):
        return Refusal("program", service, said=_reason(exc))
    if isinstance(cause, PermissionError):
        return Refusal("program", service, said=_reason(exc))
    if status in (401, 403):
        return Refusal("denied", service)
    if status == 429:
        return Refusal("busy", service)
    if status is not None and status >= 500:
        return Refusal("away", service)
    if status is not None and status >= 400:
        return Refusal("no_server", service)
    if way := way_of(cause):
        return refusal_by(way, service)
    if isinstance(exc, MCPTimeoutError) and not exc.url:
        return Refusal("starting", service)
    if isinstance(exc, MCPTimeoutError) or isinstance(
        cause, (sdk.http.TimeoutException, sdk.http.RemoteProtocolError)
    ):
        return Refusal("away", service)
    if isinstance(cause, (sdk.http.TransportError, ConnectionError)):
        return Refusal("unreached", service, said=str(cause) or type(cause).__name__)
    if sdk.code_of(cause) is not None:
        return Refusal("no_server" if exc.url else "ended", service)
    return None


def said_no(name: str, exc: BaseException) -> str:
    """The error text of a server: what it means, then the details."""
    refusal = refusal_of_server(name, exc)
    return f"{refusal.plain()}\n{exc}" if refusal else str(exc)


def _reason(exc: BaseException) -> str:
    """The end of ``MCP server <name>: <reason>``."""
    return " ".join(str(exc).split(": ", 1)[-1].split())


__all__ = ["refusal_of_server", "said_no"]
