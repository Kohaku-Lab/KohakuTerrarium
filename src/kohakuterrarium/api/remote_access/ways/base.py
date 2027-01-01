"""What a way to reach the entrance from another device has to offer."""

import asyncio
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.entrance.listener import Listener
    from kohakuterrarium.api.remote_access.ways.setup.base import WaySetup
    from kohakuterrarium.api.remote_access.ways.download import ProgramDownload


class WayError(Exception):
    """A way that cannot be opened; ``reason`` is a short code the pages translate.

    ``detail`` is for the log, ``shown`` a name or code the translated text mentions.
    """

    def __init__(self, reason: str, detail: str = "", shown: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason
        self.shown = shown


class Line:
    """An open way: the address it gave and what happens to it."""

    def __init__(self, origin: str, place: str) -> None:
        self.origin = origin
        self.place = place
        # Whether whoever leads the address here says that it does now.
        self.is_connected = True
        # Set when ``is_connected`` changed.
        self.changed = asyncio.Event()
        self._ended: asyncio.Future[str] = asyncio.get_running_loop().create_future()

    def end(self, reason: str) -> None:
        """Note that the way is gone for good."""
        if not self._ended.done():
            self._ended.set_result(reason)

    async def wait_ended(self) -> str:
        """The reason the way ended, once it did."""
        return await asyncio.shield(self._ended)

    def heard(self) -> None:
        """Note that a request came in through the address."""

    async def close(self) -> None:
        """Release what the way holds."""


class Way(Protocol):
    """One of the ways of the switch."""

    id: str
    # Which audiences can come in here: "devices", "agents", "machines".
    serves: tuple[str, ...]
    # Not promised to work well; the pages say so.
    experimental: bool
    # The address is a new one every time, so its devices end with it.
    temporary: bool
    # Opens again after a restart, until somebody closes it.
    reopens: bool
    # Gets the program the way needs, when it needs one.
    download: "ProgramDownload | None"
    # What a fixed address needs once.
    setup: "WaySetup | None"

    def missing(self) -> str | None:
        """A short code for what has to be set up first, or None when it can open."""

    def guest(self) -> tuple[str, str] | None:
        """Name and secret of the only agent that can come in, when there is just one."""

    def listen_at(self) -> tuple[str, int] | tuple[str, int, int]:
        """Host and port the entrance binds for this way, and a port to try after that."""

    async def connect(self, listener: "Listener") -> Line:
        """Lead an address to a running entrance; raises :class:`WayError`."""


__all__ = ["Line", "Way", "WayError"]
