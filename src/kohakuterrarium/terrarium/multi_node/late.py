"""Go on without the machines that answer late."""

import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from dataclasses import dataclass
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
# So many last answers are kept.
KEPT_ANSWERS = 1000

_NO_ANSWER = (RequestAbortedError, RequestTimeoutError, TimeoutError)


class NotYetError(RequestTimeoutError):
    """A machine has not answered soon; ``going_on`` is the request, which goes on."""

    def __init__(self, node: str, going_on: "asyncio.Future[Any]") -> None:
        super().__init__(f"machine {node!r} has not answered yet", node=node)
        self.going_on = going_on


@dataclass(frozen=True)
class Said:
    """What a machine answered: now (``is_new``), or the last time it was asked."""

    value: Any
    is_new: bool = True


@dataclass(frozen=True)
class _Last:
    value: Any
    # A slow machine is left alone for as long as its last answer took.
    rests_until: float


class LateMachines:
    """Which machines answer late, what they said last, and the requests to them that
    go on by themselves."""

    def __init__(self) -> None:
        self._late: set[str] = set()
        self._going_on: set[asyncio.Future[Any]] = set()
        # (machine, what was asked) -> the newest request for it, and its last answer.
        self._asked: dict[tuple[str, Hashable], asyncio.Future[Any]] = {}
        self._last: OrderedDict[tuple[str, Hashable], _Last] = OrderedDict()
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
        self, node: str, request: Awaitable[Any], *, within: float = SOON_SECONDS
    ) -> Any:
        """The answer of ``node``, or :class:`NotYetError` when it takes longer.

        The request goes on until it has its answer.
        """
        return await self._wait(node, self._begin(node, request, within), within)

    async def soon(
        self,
        node: str,
        what: Hashable,
        request: Callable[[], Awaitable[Any]],
        came_late: Callable[[Any, bool], None],
    ) -> Said:
        """The answer of ``node``, or what it said last to the same when it is late.

        :class:`NotYetError` when it is late and never said it. An answer or failure
        that comes afterwards goes to ``came_late``, with whether it is another one than
        before. A late machine is not asked the same twice at a time.
        """
        key, loop = (node, what), asyncio.get_running_loop()
        last, asked = self._last.get(key), self._asked.get(key)
        if node not in self._late:
            asked = None
        if asked is not None:
            if last is not None:
                return Said(last.value, is_new=False)
            return Said(await self._wait(node, asked, SOON_SECONDS, is_own=False))
        rests = 0.0
        if last is not None and node in self._late:
            rests = max(0.0, last.rests_until - loop.time())
        had_failed = key in self._failed
        asked = self._begin(node, _after(rests, request), SOON_SECONDS, rests)
        self._keep(key, asked, rests)

        def ended(task: asyncio.Future[Any]) -> None:
            if task.cancelled():
                return
            if (failure := task.exception()) is not None:
                came_late(failure, not had_failed)
                return
            answer = task.result()
            is_same = last is not None and not had_failed and answer == last.value
            came_late(answer, not is_same)

        if rests:
            asked.add_done_callback(ended)
            return Said(last.value, is_new=False)
        try:
            return Said(await self._wait(node, asked, SOON_SECONDS))
        except NotYetError:
            asked.add_done_callback(ended)
            if last is None:
                raise
            return Said(last.value, is_new=False)

    def outdate(self, node: str, what: Hashable) -> None:
        """A change on ``node`` made its last answer to ``what`` wrong."""
        self._last.pop((node, what), None)
        self._asked.pop((node, what), None)

    def forget(self, node: str) -> None:
        """A machine left: nothing is known of it when it comes back."""
        self._late.discard(node)
        self._heard.pop(node, None)
        for key in [key for key in self._last if key[0] == node]:
            del self._last[key]
        for key in [key for key in self._asked if key[0] == node]:
            del self._asked[key]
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

    def _keep(
        self, key: tuple[str, Hashable], task: "asyncio.Future[Any]", rests: float
    ) -> None:
        """Remember the answer of ``task``, unless a newer request had its own."""
        loop = asyncio.get_running_loop()
        begun = loop.time() + rests
        self._asked[key] = task

        def ended(_task: asyncio.Future[Any]) -> None:
            if self._asked.get(key) is not task:
                return
            del self._asked[key]
            if task.cancelled():
                return
            if task.exception() is not None:
                self._failed.add(key)
                return
            self._failed.discard(key)
            now = loop.time()
            took = now - begun
            rests = now + took if took > SOON_SECONDS else now
            self._last[key] = _Last(task.result(), rests)
            self._last.move_to_end(key)
            while len(self._last) > KEPT_ANSWERS:
                self._last.popitem(last=False)

        task.add_done_callback(ended)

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


async def _after(rests: float, request: Callable[[], Awaitable[Any]]) -> Any:
    if rests:
        await asyncio.sleep(rests)
    return await request()


__all__ = ["AGAIN_SECONDS", "SOON_SECONDS", "LateMachines", "NotYetError", "Said"]
