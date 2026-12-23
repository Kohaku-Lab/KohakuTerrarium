"""The first list of sessions a server shows; a node process starts after it.

Starting both at once would keep the page empty for longer.
"""

import asyncio
from collections.abc import AsyncIterator

from starlette.requests import HTTPConnection

# How long a server that nobody opens a page of waits for one.
WAITS_SECONDS = 3.0


class FirstList:
    """Whether a page has got its list, or none has asked for it in time."""

    def __init__(self) -> None:
        self._answered = asyncio.Event()

    def answered(self) -> None:
        self._answered.set()

    async def wait(self) -> None:
        """Return with the first answer, or ``WAITS_SECONDS`` from now."""
        try:
            await asyncio.wait_for(self._answered.wait(), WAITS_SECONDS)
        except asyncio.TimeoutError:
            return


async def tells_first_list(conn: HTTPConnection) -> AsyncIterator[None]:
    """Dependency of the route that gives the list."""
    yield
    # An app that was not started has none.
    if (first_list := getattr(conn.app.state, "first_list", None)) is not None:
        first_list.answered()


__all__ = ["FirstList", "tells_first_list"]
