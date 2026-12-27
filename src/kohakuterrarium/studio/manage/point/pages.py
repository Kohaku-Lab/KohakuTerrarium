"""The pages of KT that the user of an account has open, seen from its managers.

A page is a stream ``manage.page``. Frames of the page: ``here`` (``place``, ``layout``,
``language``, ``visible``) whenever one of them changes, ``answer`` to an ``ask``,
``guide`` (``guide``, ``at``, ``of``, ``ended``) as the user goes on, and ``take`` for the
guide of a link. Frames to the page: ``look`` and ``point``, both with an ``ask``.

A page that loads or connects again is not there for a moment. A guide that no page took is
shown in the first one that the user looks at within ``COMES_S``.
"""

import asyncio
import itertools
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort

ANSWER_S = 3.0
COMES_S = 30.0
KEPT = 20
SESSION = "session/"
SESSIONS_KEPT = 5
_numbers = itertools.count(1)


@dataclass
class Guide:
    """Steps shown to the user, and how far they are; ``at`` counts from 0."""

    id: str
    steps: list[dict[str, Any]]
    lesson: str = ""
    shown: bool = False
    at: int = 0
    ended: str = ""
    # What the page says a lesson needs first, such as "session".
    missing: str = ""


@dataclass
class Page:
    """One open page and what it said about itself."""

    port: NodePort
    place: str = ""
    layout: str = ""
    language: str = ""
    visible: bool = False
    seen: float = field(default_factory=time.monotonic)
    asked: dict[int, asyncio.Future] = field(default_factory=dict)

    async def look(self) -> tuple[list[str] | None, dict[str, str]]:
        """The controls in view, None when it does not say, and what stands on controls."""
        answer = await self.ask({"type": "look"}) or {}
        names, words = answer.get("controls"), answer.get("words")
        return (
            [str(name) for name in names] if isinstance(names, list) else None,
            {k: str(v) for k, v in words.items()} if isinstance(words, dict) else {},
        )

    async def ask(self, frame: dict[str, Any]) -> dict[str, Any] | None:
        """The answer of the page; None when it has none in time."""
        number = next(_numbers)
        answer = asyncio.get_running_loop().create_future()
        self.asked[number] = answer
        self.port.put_nowait({**frame, "ask": number})
        try:
            return await asyncio.wait_for(answer, ANSWER_S)
        except asyncio.TimeoutError:
            return None
        finally:
            self.asked.pop(number, None)


@dataclass
class _Offer:
    """A guide that waits for a page that shows it."""

    guide: Guide
    until: float = field(default_factory=lambda: time.monotonic() + COMES_S)
    pages: list[Page] = field(default_factory=list)
    taken: asyncio.Event = field(default_factory=asyncio.Event)

    def is_for(self, page: Page) -> bool:
        return (
            page.visible
            and not self.taken.is_set()
            and page not in self.pages
            and time.monotonic() < self.until
        )

    async def give(self, page: Page) -> None:
        """Have ``page`` show the guide; one that does not answer is as good as gone."""
        self.pages.append(page)
        answer = await page.ask({"type": "point", **_told(self.guide)})
        if answer is None:
            return
        self.guide.shown = bool(answer.get("shown"))
        self.guide.missing = str(answer.get("missing") or "")
        self.taken.set()


def _told(guide: Guide) -> dict[str, Any]:
    return {"guide": guide.id, "steps": guide.steps, "lesson": guide.lesson}


class Pages:
    """The open pages of one account, and the last guides made for its user."""

    def __init__(self) -> None:
        self._open: list[Page] = []
        self._guides: OrderedDict[str, Guide] = OrderedDict()
        self._offer: _Offer | None = None
        self._giving: set[asyncio.Task] = set()
        # When the last page that left did so.
        self._left = -COMES_S
        # The sessions that were in front of the user, the last one last.
        self.sessions: list[str] = []

    def front(self) -> Page | None:
        """The page the user looks at, else the one they used last."""
        return max(self._open, key=lambda p: (p.visible, p.seen), default=None)

    def last_guide(self) -> Guide | None:
        return next(reversed(self._guides.values()), None)

    async def show(self, steps: list[dict[str, Any]], lesson: str = "") -> Guide:
        """Keep a guide and show it in the front page, if one is open or just loads again.

        The page has the words of a ``lesson`` itself, in its language.
        """
        guide = Guide(secrets.token_urlsafe(6), steps, lesson)
        self._guides[guide.id] = guide
        while len(self._guides) > KEPT:
            self._guides.popitem(last=False)
        self._offer = offer = _Offer(guide)
        page = self.front()
        if page is not None:
            await offer.give(page)
        if page is not None or time.monotonic() - self._left < COMES_S:
            try:
                await asyncio.wait_for(offer.taken.wait(), ANSWER_S)
            except asyncio.TimeoutError:
                pass
        return guide

    async def follow(self, port: NodePort) -> None:
        """Take what a page says until it leaves."""
        page = Page(port)
        self._open.append(page)
        try:
            while True:
                self._take(page, await port.receive())
        finally:
            self._open.remove(page)
            self._left = time.monotonic()

    def _offer_to(self, page: Page) -> None:
        """Give ``page`` the guide that no page has taken yet."""
        offer = self._offer
        if offer is None or not offer.is_for(page):
            return
        task = asyncio.create_task(offer.give(page))
        self._giving.add(task)
        task.add_done_callback(self._giving.discard)

    def _shows(self, guide: Guide) -> None:
        """A page has ``guide`` in front of the user."""
        guide.shown = True
        if self._offer is not None and self._offer.guide is guide:
            self._offer.taken.set()

    def _saw(self, session: str) -> None:
        others = [one for one in self.sessions if one != session]
        self.sessions = [*others, session][-SESSIONS_KEPT:]

    def _take(self, page: Page, frame: dict[str, Any]) -> None:
        match frame.get("type"):
            case "here":
                page.seen = time.monotonic()
                page.visible = frame.get("visible") is True
                for name in ("place", "layout", "language"):
                    setattr(page, name, str(frame.get(name) or "")[:200])
                if page.place.startswith(SESSION):
                    self._saw(page.place.removeprefix(SESSION))
                self._offer_to(page)
            case "answer":
                answer = page.asked.get(frame.get("ask"))
                if answer is not None and not answer.done():
                    answer.set_result(frame)
            case "guide":
                guide = self._guides.get(frame.get("guide"))
                if guide is not None and isinstance(frame.get("at"), int):
                    self._shows(guide)
                    guide.at = max(0, min(frame["at"], len(guide.steps) - 1))
                    ended = frame.get("ended")
                    guide.ended = ended if ended in ("done", "closed") else ""
            case "take":
                guide = self._guides.get(frame.get("guide"))
                told = _told(guide or Guide(str(frame.get("guide")), []))
                page.port.put_nowait({"type": "point", **told})
                if guide is not None:
                    self._shows(guide)
                    self._offer = None


_pages: "WeakKeyDictionary[Any, Pages]" = WeakKeyDictionary()


def pages_of(engine: Any) -> Pages:
    """The pages of the account that works in ``engine``."""
    return _pages.setdefault(engine, Pages())


@node_stream("manage.page")
async def manage_page(service: Any, port: NodePort) -> None:
    """An open page of the user of this engine."""
    port.ready()
    await pages_of(service.engine).follow(port)


__all__ = ["Guide", "Page", "Pages", "pages_of"]
