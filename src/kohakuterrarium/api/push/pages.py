"""The open pages of every account: which device each is on and what it shows.

A page says so when that changes, and again when it is asked. A phone that lost its
network does not answer, whatever its page said before.
"""

import asyncio
import json
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from itertools import count
from typing import Any

# So long an open page has to say whether somebody is at it.
ANSWER_SECONDS = 3.0
# Who did nothing for so long may have left the page as it was.
AT_IT_SECONDS = 60.0


@dataclass(frozen=True)
class Here:
    """What a page says: ``front`` while it is on the screen and has the keys, the
    ``sessions`` it shows, and since when nobody touched it."""

    device: str = ""
    front: bool = False
    sessions: tuple[str, ...] = ()
    touched: float = 0.0

    def is_read(self, names: Collection[str]) -> bool:
        """Whether somebody is at the page and it shows the session with one of ``names``."""
        recent = time.monotonic() - self.touched < AT_IT_SECONDS
        return self.front and recent and not set(names).isdisjoint(self.sessions)


class OpenPage:
    """One page, as its socket for changes sees it. ``ask`` sends it a question's number."""

    def __init__(self, pages: "OpenPages", user: int | None, ask: Callable) -> None:
        self._pages = pages
        self.user = user
        self.ask = ask
        self.here = Here()
        # Said where its user is, and did not answer when it was asked last.
        self.told = False
        self.silent = False
        self.awaited: dict[int, asyncio.Future] = {}

    def takes(self, text: str) -> bool:
        """Whether this message of the page was about where the user is."""
        if not text.startswith('{"here"'):
            return False
        try:
            said = json.loads(text)["here"]
            idle = max(0.0, float(said.get("idle") or 0))
            here = Here(
                device=str(said.get("device") or ""),
                front=bool(said.get("front")),
                sessions=tuple(str(one) for one in said.get("sessions") or ())[:20],
                touched=time.monotonic() - idle,
            )
            answer = said.get("answer")
        except (ValueError, TypeError, KeyError, AttributeError):
            return True
        self.here, self.told, self.silent = here, True, False
        if (waits := self.awaited.pop(answer, None)) is not None and not waits.done():
            waits.set_result(here)
        else:
            self._pages.on_change(self.user)
        return True

    def leave(self) -> None:
        self._pages.part(self)


class OpenPages:
    """``on_change`` is called with the account of a page that says something new, or left."""

    def __init__(self, on_change: Callable[[int | None], Any]) -> None:
        self.on_change = on_change
        self._pages: set[OpenPage] = set()
        self._numbers = count(1)

    def join(self, user: int | None, ask: Callable[[int], Any]) -> OpenPage:
        page = OpenPage(self, user, ask)
        self._pages.add(page)
        return page

    def part(self, page: OpenPage) -> None:
        self._pages.discard(page)
        for waits in page.awaited.values():
            waits.cancel()
        self.on_change(page.user)

    def now(self, user: int | None) -> list[Here]:
        """What the pages of an account said last."""
        return [page.here for page in self._pages if page.user == user]

    async def look(self, user: int | None) -> list[Here]:
        """What those say that answer now; a page in front is believed only then."""
        return await self._ask([page for page in self._pages if page.user == user])

    async def meet(self, user: int | None) -> None:
        """Have those say it that never did; a page tells every change from then on."""
        mine = [page for page in self._pages if page.user == user]
        await self._ask([page for page in mine if not page.told and not page.silent])

    async def _ask(self, pages: list[OpenPage]) -> list[Here]:
        number = next(self._numbers)
        loop = asyncio.get_running_loop()
        asked = []
        for page in pages:
            page.awaited[number] = waits = loop.create_future()
            asked.append((page, waits))
            page.ask(number)
        # Other clients of the socket never answer, so they are waited for once only.
        slow = [waits for page, waits in asked if not page.silent]
        if slow:
            await asyncio.wait(slow, timeout=ANSWER_SECONDS)
        for page, waits in asked:
            page.awaited.pop(number, None)
            page.silent = not waits.done()
        return [
            waits.result()
            for _, waits in asked
            if waits.done() and not waits.cancelled()
        ]


__all__ = ["Here", "OpenPage", "OpenPages"]
