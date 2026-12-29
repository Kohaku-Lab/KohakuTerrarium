"""Go on without the machines that answer late."""

import asyncio
import pickle
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
from typing import Any

from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestTimeoutError,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So long everybody waits for a machine whose answer can come later.
SOON_SECONDS = 1.0
# So long when its last answer was late, or is still to come.
AGAIN_SECONDS = 0.25
# So long after its last answer a late machine counts as told of now.
CURRENT_SECONDS = 20.0
# The last answers that are kept have so many bytes together.
KEPT_BYTES = 32 * 1024 * 1024

_NO_ANSWER = (RequestAbortedError, RequestTimeoutError, TimeoutError)


class NotYetError(RequestTimeoutError):
    """A machine has not answered soon; ``going_on`` is the request, which goes on."""

    def __init__(self, node: str, going_on: "asyncio.Future[Any]") -> None:
        super().__init__(f"machine {node!r} has not answered yet", node=node)
        self.going_on = going_on


@dataclass(frozen=True)
class Said:
    """What a machine answered, and when it was asked for that."""

    value: Any
    asked: float
    # What it said an earlier time, for it is late now.
    is_kept: bool = False


@dataclass(frozen=True)
class _Last:
    """An answer that is kept, packed: every reader gets one of their own."""

    packed: bytes
    asked: float
    # A slow machine is left alone for as long as its last answer took.
    rests_until: float

    def said(self) -> Said:
        return Said(pickle.loads(self.packed), self.asked, is_kept=True)


Request = Callable[[], Awaitable[Any]]
# Hears what comes after nobody waits for it any more: the answer or failure, and
# whether it is another one than before.
CameLate = Callable[[Any, bool], None]


@dataclass(eq=False)
class _Asked:
    """The newest request for one thing."""

    before: _Last | None
    # When it left; None while it lets the machine rest.
    sent: float | None = None
    task: "asyncio.Future[Any] | None" = None
    came_late: CameLate | None = None


class LateMachines:
    """Which machines answer late, what they said last, and the requests to them that
    go on by themselves."""

    def __init__(self) -> None:
        self._late: set[str] = set()
        self._going_on: set[asyncio.Future[Any]] = set()
        # (machine, what was asked) -> the newest request for it, and its last answer.
        self._asked: dict[tuple[str, Hashable], _Asked] = {}
        # Who wanted to know after that had left: the next request is for them too.
        self._waiting: dict[tuple[str, Hashable], tuple[Request, CameLate]] = {}
        self._last: OrderedDict[tuple[str, Hashable], _Last] = OrderedDict()
        self._bytes = 0
        self._failed: set[tuple[str, Hashable]] = set()
        self._heard: dict[str, float] = {}

    def __contains__(self, node: str) -> bool:
        return node in self._late

    def is_behind(self, node: str) -> bool:
        """Whether a late machine that is being asked said nothing for a while."""
        if node not in self._late or all(node != one for one, _what in self._asked):
            return False
        heard = self._heard.get(node)
        now = asyncio.get_running_loop().time()
        return heard is None or now - heard > CURRENT_SECONDS

    async def ask(
        self, node: str, request: Awaitable[Any], *, within: float | None = None
    ) -> Any:
        """The answer of ``node``, or :class:`NotYetError` when it takes longer.

        The request goes on until it has its answer.
        """
        within = SOON_SECONDS if within is None else within
        return await self._wait(node, self._begin(node, request, within), within)

    async def soon(
        self, node: str, what: Hashable, request: Request, came_late: CameLate
    ) -> Said:
        """The answer of ``node``, or what it said last to the same when it is late.

        It is for what is shown: nothing is decided from an answer that ``is_kept``.
        :class:`NotYetError` when the machine is late and never said it. What comes
        afterwards goes to ``came_late``. A late machine is not asked the same twice at
        a time: who asks while an earlier request is under way hears of the next one.
        Of several who wait for the same the last one hears it, for all of them.
        """
        key, loop = (node, what), asyncio.get_running_loop()
        last, asked = self._last.get(key), self._asked.get(key)
        if asked is not None and node in self._late:
            if asked.sent is not None:
                self._waiting[key] = (request, came_late)
            if last is not None:
                return last.said()
            answer = await self._wait(node, asked.task, SOON_SECONDS, is_own=False)
            return Said(deepcopy(answer), asked.sent)
        rests = 0.0
        if last is not None and node in self._late:
            rests = max(0.0, last.rests_until - loop.time())
        asked = self._send(key, request, rests)
        if rests:
            asked.came_late = came_late
            return last.said()
        try:
            answer = await self._wait(node, asked.task, SOON_SECONDS, is_own=False)
        except NotYetError:
            asked.came_late = came_late
            if last is None:
                raise
            return last.said()
        except asyncio.CancelledError:
            # Others may wait for the same.
            asked.came_late = came_late
            raise
        return Said(answer, asked.sent)

    def outdate(self, node: str, what: Hashable) -> None:
        """A change on ``node`` made its last answer to ``what`` wrong."""
        self._drop((node, what))
        self._asked.pop((node, what), None)

    def forget(self, node: str) -> None:
        """A machine left: nothing is known of it when it comes back."""
        self._late.discard(node)
        self._heard.pop(node, None)
        for key in [key for key in self._last if key[0] == node]:
            self._drop(key)
        for key in [key for key in self._asked if key[0] == node]:
            del self._asked[key]
        for key in [key for key in self._waiting if key[0] == node]:
            del self._waiting[key]
        self._failed = {key for key in self._failed if key[0] != node}

    def close(self) -> None:
        """End the requests that still go on."""
        for task in list(self._going_on):
            task.cancel()

    def _begin(
        self, node: str, request: Awaitable[Any], within: float, rests: float = 0.0
    ) -> "asyncio.Future[Any]":
        loop = asyncio.get_running_loop()
        begun, task = loop.time() + rests, asyncio.ensure_future(request)

        def ended(_task: asyncio.Future[Any]) -> None:
            self._going_on.discard(task)
            # A refusal is an answer too.
            if task.cancelled() or isinstance(task.exception(), _NO_ANSWER):
                return
            self._heard[node] = loop.time()
            if loop.time() - begun <= within:
                self._late.discard(node)
            else:
                self._late.add(node)

        self._going_on.add(task)
        task.add_done_callback(ended)
        return task

    def _send(
        self, key: tuple[str, Hashable], request: Request, rests: float
    ) -> _Asked:
        """Ask for something once the machine has rested."""
        loop = asyncio.get_running_loop()
        asked = self._asked[key] = _Asked(self._last.get(key))
        if (waiting := self._waiting.pop(key, None)) is not None:
            asked.came_late = waiting[1]

        async def send() -> Any:
            if rests:
                await asyncio.sleep(rests)
            asked.sent = loop.time()
            return await request()

        asked.task = self._begin(key[0], send(), SOON_SECONDS, rests)
        asked.task.add_done_callback(partial(self._ended, key, asked))
        return asked

    def _ended(
        self, key: tuple[str, Hashable], asked: _Asked, task: "asyncio.Future[Any]"
    ) -> None:
        """Keep an answer, unless a newer request has its own, and tell of it."""
        is_newest = self._asked.get(key) is asked
        if is_newest:
            del self._asked[key]
        if task.cancelled():
            return
        failure, had_failed = task.exception(), key in self._failed
        answer = task.result() if failure is None else failure
        if is_newest:
            self._keep(key, asked, answer)
        if key in self._waiting and key not in self._asked:
            last, now = self._last.get(key), asyncio.get_running_loop().time()
            rests = max(0.0, last.rests_until - now) if last else 0.0
            self._send(key, self._waiting[key][0], rests)
        if asked.came_late is None:
            return
        if failure is not None:
            is_news = not had_failed
        else:
            is_news = had_failed or asked.before is None
            is_news = is_news or asked.before.said().value != answer
        asked.came_late(answer, is_news)

    def _keep(self, key: tuple[str, Hashable], asked: _Asked, answer: Any) -> None:
        if isinstance(answer, BaseException):
            self._failed.add(key)
            return
        self._failed.discard(key)
        now = asyncio.get_running_loop().time()
        took = now - asked.sent
        rests_until = now + took if took > SOON_SECONDS else now
        self._drop(key)
        self._last[key] = _Last(pickle.dumps(answer), asked.sent, rests_until)
        self._bytes += len(self._last[key].packed)
        while self._bytes > KEPT_BYTES:
            self._drop(next(iter(self._last)))

    def _drop(self, key: tuple[str, Hashable]) -> None:
        if (last := self._last.pop(key, None)) is not None:
            self._bytes -= len(last.packed)

    async def _wait(
        self,
        node: str,
        task: "asyncio.Future[Any]",
        within: float,
        is_own: bool = True,
    ) -> Any:
        patience = min(within, AGAIN_SECONDS) if node in self._late else within
        try:
            await asyncio.wait({task}, timeout=patience)
        except asyncio.CancelledError:
            if is_own:
                task.cancel()
            raise
        if task.done():
            return task.result()
        if node not in self._late:
            logger.info("machine answers late", node=node)
            self._late.add(node)
        raise NotYetError(node, task)


async def in_the_end(answer: Any) -> Any:
    """``answer``; where a machine has :class:`NotYetError`, what it says when it does."""
    if isinstance(answer, NotYetError):
        return await asyncio.shield(answer.going_on)
    if isinstance(answer, BaseException):
        raise answer
    return answer


__all__ = [
    "AGAIN_SECONDS",
    "SOON_SECONDS",
    "LateMachines",
    "NotYetError",
    "Said",
    "in_the_end",
]
