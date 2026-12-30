"""The lines that are open, one to each place, shared by all creatures that work there."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.called import callers_of, open_called
from kohakuterrarium.hypha.lines.line import START, Line, NoPythonError
from kohakuterrarium.hypha.lines.python import bring
from kohakuterrarium.hypha.lines.ssh import open_ssh
from kohakuterrarium.hypha.link import Link
from kohakuterrarium.hypha.place import CALLED, CONTAINER, Place, SSH, parse_place
from kohakuterrarium.hypha.saved import opened_by
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

open_container = deferred("kohakuterrarium.hypha.lines.docker:open_container")

logger = get_logger(__name__)

# A line that nobody uses stays open for so long.
IDLE_S = 60.0
# Calls that come right after a failed try get its reason instead of a new try. Where the
# user has to do something first it holds for longer: a server shuts out who fails often.
AGAIN_S, AGAIN_FOR_THE_USER_S = 2.0, 15.0

# How long KT waits before it tries a lost line again; the last one from then on.
WAITS_S = (1.0, 2.0, 5.0, 15.0, 60.0)
# A line that held for so long begins with the first of them.
HELD_S = 30.0
# What no waiting changes: the user has to do something first.
FOR_THE_USER = frozenset(
    {
        "login",
        "locked",
        "host_unknown",
        "host_changed",
        "host_differs",
        "no_list",
        "no_ssh",
    }
    | {"no_docker", "no_container", "no_python", "not_linux"}
)

OFF, CONNECTING, CONNECTED = "off", "connecting", "connected"
# Lost and tried again by itself, and lost until the user does something.
AGAIN, LOST = "again", "lost"
_WAYS = {SSH: open_ssh, CONTAINER: open_container}

Hears = Callable[["Lead"], None]


async def open_line(place: Place, whose: str = "", run: str = START) -> Line:
    """A new line to ``place``, whose other end runs ``run``. ``whose`` is the folder of
    the account that a machine must have called."""
    if place.kind == CALLED:
        return await open_called(place, whose)
    return await _WAYS[place.kind](place, run)


async def link_over(
    opens: Callable[[str], Awaitable[Line]],
    bringing: Callable[[], None] = lambda: None,
) -> Link:
    """A new hand behind the line that ``opens`` gives for a script, with a Python brought
    there when it has none; ``bringing`` hears of that."""
    line = await opens(START)
    try:
        return await Link.open(line)
    except NoPythonError as missing:
        logger.info("Bringing a Python", machine=missing.machine)
        bringing()
        await bring(opens, missing)
        return await Link.open(await opens(START))


async def open_link(place: Place, whose: str = "") -> Link:
    """A new hand at ``place``."""
    return await link_over(partial(open_line, place, whose))


class Lead:
    """The one line to a place, opened when somebody needs it.

    As long as creatures work over it a lost line is tried again by itself. What ran
    when it was lost is over, and is not begun again.
    """

    def __init__(self, place: Place, whose: str = "") -> None:
        self.place, self._whose = place.at(""), whose
        self.link: Link | None = None
        self.state, self.reason = OFF, None
        self._opening: asyncio.Task | None = None
        self._failed_at = self._opened_at = 0.0
        self._tries = 0
        self._next: asyncio.TimerHandle | None = None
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
        if not self._hears and self._next is not None:
            self._wait_no_more()
            self._tell(OFF)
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
            if self.reason:
                is_theirs = self.reason.code in FOR_THE_USER
                holds = AGAIN_FOR_THE_USER_S if is_theirs else AGAIN_S
                if time.monotonic() - self._failed_at < holds:
                    raise self.reason
            self._begin()
        return await asyncio.shield(self._opening)

    def _begin(self) -> None:
        self._wait_no_more()
        self._opening = asyncio.create_task(self._open())
        self._opening.add_done_callback(self._opened)

    def _wait_no_more(self) -> None:
        if self._next is not None:
            self._next.cancel()
            self._next = None

    def try_now(self) -> None:
        """Do not wait for the next try, when there is one."""
        if self._next is not None:
            self._begin()

    async def again(self) -> Link:
        """The same, now, whatever failed a moment ago."""
        self._failed_at = 0.0
        return await self.get()

    async def _open(self) -> Link:
        self._tell(*((AGAIN, self.reason) if self._tries else (CONNECTING, None)))
        link = await open_link(self.place, self._whose)
        link.on_lost = self._lost
        if link.lost is not None:
            raise link.lost
        self.link, self._opened_at = link, time.monotonic()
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
        self._gone(error)

    def _lost(self, reason: LineError) -> None:
        logger.info("A line was lost", place=self.place.base, reason=str(reason))
        self.link = None
        if time.monotonic() - self._opened_at > HELD_S:
            self._tries = 0
        self._gone(reason)

    def _gone(self, reason: LineError) -> None:
        """Try again after a while, where somebody works and trying may help."""
        if not self._hears or reason.code in FOR_THE_USER:
            self._tries = 0
            self._tell(LOST, reason)
            return
        wait = WAITS_S[min(self._tries, len(WAITS_S) - 1)]
        self._tries += 1
        self._next = asyncio.get_running_loop().call_later(wait, self._begin)
        self._tell(AGAIN, reason)

    def _tell(self, state: str, reason: LineError | None = None) -> None:
        self.state, self.reason = state, reason
        for hears in list(self._hears):
            hears(self)

    async def end(self) -> None:
        """Close the line and what runs over it."""
        self._wait_no_more()
        self._tries = 0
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


_leads: WeakKeyDictionary[Any, dict[tuple[str, str], Lead]] = WeakKeyDictionary()


def whose(engine: Any, place: Place | None = None) -> str:
    """The account of ``engine`` by its folder, empty for a KT without accounts. With a
    ``place`` the account it called: of a machine opened to all that is another one.

    Where both have a machine of that name, the name that the list gives to the opened
    one tells which is meant; without it that is the own one, asleep or not.
    """
    account = str(getattr(engine, "data_dir", None) or "")
    if place is None or place.kind != CALLED:
        return account
    opened = opened_by(place)
    if opened is None or opened.account == account:
        return account
    is_own = place.target in callers_of(account).known
    return account if is_own and place.name != opened.place.name else opened.account


def lead_to(place: Place, account: str = "") -> Lead:
    """The line to ``place`` in this program, open or not. A machine that calls has one
    for the ``account`` it called only."""
    here = _leads.setdefault(asyncio.get_running_loop(), {})
    key = (place.base, account if place.kind == CALLED else "")
    if key not in here:
        here[key] = Lead(place, key[1])
    return here[key]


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
    "AGAIN",
    "CONNECTED",
    "CONNECTING",
    "LOST",
    "OFF",
    "Lead",
    "end_all",
    "end_unused",
    "lead_to",
    "link_over",
    "open_link",
    "reach",
    "whose",
]
