"""Connecting to one of a host's addresses, and why a connection could not be made."""

import asyncio
import errno
from collections.abc import Awaitable, Callable

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Streams = tuple[asyncio.StreamReader, asyncio.StreamWriter]
Dialer = Callable[[str, int], Awaitable[Streams]]

LOCAL_PORT_ROUNDS = 3
LOCAL_PORT_PAUSE_S = 0.2

_NO_LOCAL_PORT = frozenset({errno.EADDRINUSE, errno.EADDRNOTAVAIL, errno.ENOBUFS})
# A Windows event loop reports these for a refused connection, and for a local
# port whose last connection to the same server has not run out.
_WIN_REFUSED = 1225
_WIN_PORT_TIED = 52


class DialError(Exception):
    """No address could be connected to; the text is the reason, empty when unknown."""


def lacks_local_port(exc: BaseException) -> bool:
    """Whether a connection failed on this computer, for want of a usable port."""
    return isinstance(exc, OSError) and (
        exc.errno in _NO_LOCAL_PORT or getattr(exc, "winerror", None) == _WIN_PORT_TIED
    )


def failure_reason(exc: BaseException) -> str:
    """A short reason for a failed connection, empty when there is none to tell."""
    if lacks_local_port(exc):
        return "this computer had no free network port"
    if isinstance(exc, asyncio.TimeoutError):
        return "no answer in time"
    if (
        isinstance(exc, ConnectionRefusedError)
        or getattr(exc, "winerror", None) == _WIN_REFUSED
    ):
        return "the connection was refused"
    return ""


async def dial_first(
    dialer: Dialer, addresses: list[str], port: int, timeout: float
) -> tuple[Streams, str]:
    """Connect to the first address that answers; return the streams and the address.

    An address that failed for want of a local port is dialled again in the
    next of ``LOCAL_PORT_ROUNDS`` rounds: nothing was sent to it yet.
    """
    left = addresses
    for round_ in range(LOCAL_PORT_ROUNDS):
        if round_:
            await asyncio.sleep(LOCAL_PORT_PAUSE_S)
        short: list[str] = []
        for address in left:
            try:
                return await asyncio.wait_for(dialer(address, port), timeout), address
            except (OSError, asyncio.TimeoutError) as exc:
                failed = exc
            if lacks_local_port(failed):
                short.append(address)
                reason = failure_reason(failed)
            elif not short:
                reason = failure_reason(failed)
            logger.debug(
                "Browser connection failed",
                address=f"{address}:{port}",
                error=f"{type(failed).__name__}: {failed}",
            )
        if not short:
            break
        left = short
    raise DialError(reason)
