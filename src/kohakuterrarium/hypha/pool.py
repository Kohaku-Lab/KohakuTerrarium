"""The lines that are open, one to each place, shared by all creatures that work there."""

import asyncio
import time
from collections.abc import Callable
from functools import partial
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.called import open_called
from kohakuterrarium.hypha.lines.docker import open_container
from kohakuterrarium.hypha.lines.line import START, Line, NoPythonError
from kohakuterrarium.hypha.lines.python import bring
from kohakuterrarium.hypha.lines.ssh import open_ssh
from kohakuterrarium.hypha.link import Link
from kohakuterrarium.hypha.place import CALLED, CONTAINER, Place, SSH, parse_place
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A line that nobody uses stays open for so long.
IDLE_S = 60.0
# Calls that come right after a failed try get its reason instead of a new try.
AGAIN_S = 2.0

OFF, CONNECTING, CONNECTED, LOST = "off", "connecting", "connected", "lost"
_WAYS = {SSH: open_ssh, CONTAINER: open_container}

Hears = Callable[["Lead"], None]


async def open_line(place: Place, run: str = START) -> Line:
    """A new line to ``place``, whose other end runs ``run``."""
    if place.kind == CALLED:
        return await open_called(place)
    return await _WAYS[place.kind](place, run)


async def open_link(place: Place) -> Link:
    """A new hand at ``place``, with a Python brought there when it has none."""
    line = await open_line(place)
    try:
        return await Link.open(line)
    except NoPythonError as missing:
        logger.info("Bringing a Python", place=place.base, machine=missing.machine)
        await bring(partial(open_line, place), missing)
        return await Link.open(await open_line(place))


class Lead:
    """The one line to a place, opened when somebody needs it."""

    def __init__(self, place: Place) -> None:
        self.place = place.at("")
        self.link: Link | None = None
        self.state, self.reason = OFF, None
        self._opening: asyncio.Task | None = None
        self._failed_at = 0.0
        self._users: set[Any] = set()
        self._hears: set[Hears] = set()
        self._closing: asyncio.TimerHandle | None = None
        self._ending: asyncio.Future | None = None

    def join(self, user: Any, hears: Hears | None = None) -> None:
        """``user`` works over this line from now on."""
        self._users.add(user)
        if hears is not None:
            self._hears.add(hears)
        if self._closing is not None:
            self._closing.cancel()
            self._closing = None

    def leave(self, user: Any, hears: Hears | None = None) -> None:
        """``user`` needs it no more; the last one lets it close after a while."""
        self._users.discard(user)
        self._hears.discard(hears)
        self._rest()

    def _rest(self) -> None:
        """Let an open line that nobody uses close after a while."""
        if self._users or self.link is None or self._closing is not None:
            return
        loop = asyncio.get_running_loop()
        self._closing = loop.call_later(IDLE_S, self._close_soon)

    @property
    def is_used(self) -> bool:
        """Whether somebody works over the line."""
        return bool(self._users)

    def _close_soon(self) -> None:
        self._closing = None
        if not self._users and self.link is not None:
            self._ending = asyncio.ensure_future(self.end())

    async def get(self) -> Link:
        """The open line; one that is not open is tried once. Raises ``LineError``."""
        if self.link is not None and self.link.alive:
            return self.link
        if self._opening is None:
            if self.reason and time.monotonic() - self._failed_at < AGAIN_S:
                raise self.reason
            self._opening = asyncio.create_task(self._open())
            self._opening.add_done_callback(self._opened)
        return await asyncio.shield(self._opening)

    async def again(self) -> Link:
        """The same, now, whatever failed a moment ago."""
        self._failed_at = 0.0
        return await self.get()

    async def _open(self) -> Link:
        self._tell(CONNECTING)
        link = await open_link(self.place)
        link.on_lost = self._lost
        self.link = link
        self._tell(CONNECTED)
        return link

    def _opened(self, opening: asyncio.Task) -> None:
        self._opening = None
        if opening.cancelled():
            return
        if (error := opening.exception()) is None:
            # Whoever asked for it may be gone by now.
            self._rest()
            return
        if not isinstance(error, LineError):
            logger.error("No line to a place", place=self.place.base, error=str(error))
            error = LineError(str(error) or type(error).__name__)
        self._failed_at = time.monotonic()
        self._tell(LOST, error)

    def _lost(self, reason: LineError) -> None:
        logger.info("A line was lost", place=self.place.base, reason=str(reason))
        self.link = None
        self._tell(LOST, reason)

    def _tell(self, state: str, reason: LineError | None = None) -> None:
        self.state, self.reason = state, reason
        for hears in list(self._hears):
            hears(self)

    async def end(self) -> None:
        """Close the line and what runs over it."""
        link, self.link = self.link, None
        if link is not None:
            await link.close()
        self._tell(OFF)

    def to_dict(self) -> dict[str, Any]:
        """The state of the line, for clients."""
        return {
            "state": self.state,
            "reason": self.reason.payload() if self.reason else None,
        }


_leads: WeakKeyDictionary[Any, dict[str, Lead]] = WeakKeyDictionary()


def lead_to(place: Place) -> Lead:
    """The line to ``place`` in this program, open or not."""
    here = _leads.setdefault(asyncio.get_running_loop(), {})
    if place.base not in here:
        here[place.base] = Lead(place)
    return here[place.base]


async def reach(text: str) -> None:
    """Open the line to a place before anything needs it; raises when there is none. It
    stays a while for whoever works there."""
    user, lead = object(), lead_to(parse_place(text))
    lead.join(user)
    try:
        await lead.again()
    finally:
        lead.leave(user)


async def end_all() -> None:
    """Close every line, when KT ends."""
    leads = list(_leads.get(asyncio.get_running_loop(), {}).values())
    await asyncio.gather(*(lead.end() for lead in leads), return_exceptions=True)


async def end_unused() -> None:
    """Close the lines that no creature works over any more."""
    for lead in list(_leads.get(asyncio.get_running_loop(), {}).values()):
        if not lead.is_used and lead.link is not None:
            await lead.end()


__all__ = [
    "CONNECTED",
    "CONNECTING",
    "LOST",
    "OFF",
    "Lead",
    "end_all",
    "end_unused",
    "lead_to",
    "open_link",
    "reach",
]
