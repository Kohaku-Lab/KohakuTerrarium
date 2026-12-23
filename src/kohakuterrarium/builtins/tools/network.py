"""The sandbox's network policy, for tools that open connections themselves."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from kohakuterrarium.modules.sandbox.services import NetworkPolicy

if TYPE_CHECKING:
    import httpx

DEFAULT_PORTS = {"http": 80, "https": 443}

_active: ContextVar[NetworkPolicy | None] = ContextVar(
    "tool_network_policy", default=None
)


class HopRefused(Exception):
    """A request, or a redirect it followed, goes where the policy refuses it."""


@contextmanager
def policy_of(context: Any) -> Iterator[NetworkPolicy | None]:
    """Judge the connections made in this block by the policy of a tool call.

    Yields None, and refuses nothing, for a call without a network policy.
    """
    services = getattr(context, "runtime_services", None) or {}
    policy = services.get("network_policy")
    token = _active.set(policy)
    try:
        yield policy
    finally:
        _active.reset(token)


def active_policy() -> NetworkPolicy | None:
    """The policy of the tool call in progress, if it has one."""
    return _active.get()


def refusal(url: str) -> str | None:
    """Why the active policy refuses to connect to ``url``; None to go ahead."""
    policy = _active.get()
    if policy is None:
        return None
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or DEFAULT_PORTS.get(parts.scheme, 0)
    reason = policy.check(host, port)
    return f"{host}:{port}: {reason}" if reason else None


async def _check_hop(request: "httpx.Request") -> None:
    if reason := refusal(str(request.url)):
        raise HopRefused(reason)


# ``event_hooks`` of an httpx client: judges each request and each redirect.
HOP_HOOKS = {"request": [_check_hop]}
