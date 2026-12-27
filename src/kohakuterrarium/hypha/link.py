"""One line to a hand at another place: calls, streams and what the hand asks for."""

import asyncio
import contextlib
import time
from collections.abc import Callable
from itertools import count
from typing import Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.hypha import code
from kohakuterrarium.hypha.errors import LineError, LineLostError, ThereError
from kohakuterrarium.hypha.frames import SIZES, frame, parsed, sizes
from kohakuterrarium.hypha.lines.line import Line, until_ready
from kohakuterrarium.hypha.received import (
    ABOUT,
    ANSWERS,
    FRAMES,
    TOLD,
    taken,
    taken_frame,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PING_S = 15.0
# Without a sign from there for so long, the line counts as lost.
SILENCE_S = 45.0
# How long a stopped call is waited for; its programs end there also without that.
STOP_S = 1.5
READY_S = 40.0
# So many bytes of one stream may wait to be taken; a frame counts as a few at least.
MOST_WAITING, _FRAME = 64 * 1024 * 1024, 256
MOST_REASON = 4000
# Modules that may be asked for at the same time.
MOST_WANTED = 1000
_ERRORS = (
    FileNotFoundError,
    FileExistsError,
    IsADirectoryError,
    NotADirectoryError,
    PermissionError,
    OSError,
    ValueError,
)

Tell = Callable[[dict[str, Any], bytes], None]


class LinkStream:
    """KT's end of a stream."""

    def __init__(self, link: "Link", number: int, shape: Callable[[Any], Any]) -> None:
        self._link, self._number, self._shape = link, number, shape
        self._size = 0
        self._frames: asyncio.Queue[tuple[dict[str, Any], bytes] | None] = (
            asyncio.Queue()
        )
        self.answer: asyncio.Future | None = None

    def _take(self, head: dict[str, Any], body: bytes) -> None:
        self._size += len(body) + _FRAME
        if self._size > MOST_WAITING:
            raise ValueError("a stream sends more than anybody takes")
        self._frames.put_nowait((taken_frame(self._shape, head), body))

    async def receive(self) -> tuple[dict[str, Any], bytes]:
        """The next frame from there; ``EOFError`` after the last, or why it failed."""
        if (got := await self._frames.get()) is not None:
            self._size -= len(got[1]) + _FRAME
            return got
        self._frames.put_nowait(None)
        if not self.answer.cancelled() and self.answer.exception() is not None:
            raise self.answer.exception()
        raise EOFError

    async def send(self, head: dict[str, Any], body: bytes = b"") -> None:
        """Send a frame, waiting while the line is full."""
        await self._link.send({"to": self._number, "frame": head}, body)

    async def close(self) -> None:
        """End the work there."""
        if not self.answer.done():
            self._link.put({"stop": self._number})
            await asyncio.wait({self.answer}, timeout=STOP_S)


class Link:
    """A hand at another place, as long as its line holds."""

    def __init__(self, line: Line) -> None:
        self._line = line
        self._numbers = count(1)
        self._waiting: dict[int, asyncio.Future] = {}
        self._tells: dict[int, Tell] = {}
        self._giving = asyncio.Lock()
        self._sent: set[str] = set()
        # Packages of the user whose tools may run there.
        self.packages: frozenset[str] = frozenset()
        self.about: dict[str, Any] = {}
        self.lost: LineError | None = None
        self._ready: asyncio.Future = asyncio.get_running_loop().create_future()
        self._heard = time.monotonic()
        self._tasks: set[asyncio.Task] = set()
        self._closed = False
        self.on_lost: Callable[[LineError], None] | None = None

    @classmethod
    async def open(cls, line: Line) -> "Link":
        """Start the hand behind ``line``; raises :class:`LineError`."""
        try:
            await asyncio.wait_for(until_ready(line), READY_S)
            link = cls(line)
            boot = await asyncio.to_thread(code.boot)
            first, names = await asyncio.to_thread(code.first)
            link._sent |= names
            line.write(len(boot).to_bytes(4, "big") + boot + frame({}, first))
            await line.drain()
            link.start(link._read())
            await asyncio.wait_for(asyncio.shield(link._ready), READY_S)
        except asyncio.TimeoutError:
            await line.close()
            raise LineError("There was no answer in time", "no_answer") from None
        except BaseException:
            await line.close()
            raise
        link.start(link._ping())
        return link

    @property
    def alive(self) -> bool:
        return self.lost is None

    def start(self, work: Any) -> asyncio.Task:
        """Run ``work`` as long as the line holds."""
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # -- what goes there ------------------------------------------------

    def let_travel(self, package: str) -> None:
        """Let the modules of a package of the user be asked for."""
        if package not in self.packages:
            self.packages |= {package}
            self.put({"ours": package})

    def put(self, head: dict[str, Any], body: bytes = b"") -> None:
        """Send a frame without waiting."""
        if self.alive:
            self._line.write(frame(head, body))

    async def send(self, head: dict[str, Any], body: bytes = b"") -> None:
        """Send a frame, waiting while the line is full."""
        if self.lost is not None:
            raise self.lost
        self._line.write(frame(head, body))
        await self._line.drain()

    async def ask(
        self,
        do: str,
        *,
        data: bytes | None = None,
        tell: Tell | None = None,
        **given: Any,
    ) -> Any:
        """Run ``"module:function"`` there with ``given`` and return what it returns, as
        far as ``received.py`` knows it.

        ``data`` arrives as an argument of that name. ``tell`` hears what the function
        tells while it runs. Cancelled here, it is stopped there first.
        """
        if do not in ANSWERS:
            raise KeyError(f"no shape for the answer to {do}")
        number, answer = self._expect(tell)
        head = {"id": number, "do": do, "with": given}
        if data is not None:
            head["bytes"] = True
        if tell is not None:
            head["events"] = True
        try:
            await self.send(head, data or b"")
            return taken(do, await asyncio.shield(answer))
        except asyncio.CancelledError:
            # What it ran ends there on its own; the user does not wait for a hand that
            # does not answer.
            self.put({"stop": number})
            await asyncio.wait({answer}, timeout=STOP_S)
            raise
        finally:
            if answer.done() or self.lost is not None:
                self._forget(number)
            else:
                answer.add_done_callback(lambda _: self._forget(number))

    async def stream(self, do: str, **given: Any) -> LinkStream:
        """Open a stream to ``"module:function"``, which gets a port."""
        shape = FRAMES[do]
        number, answer = self._expect(None)
        stream = LinkStream(self, number, shape)
        self._tells[number], stream.answer = stream._take, answer

        def ended(_: asyncio.Future) -> None:
            self._forget(number)
            stream._frames.put_nowait(None)

        answer.add_done_callback(ended)
        await self.send({"id": number, "do": do, "with": given, "stream": True})
        return stream

    def _forget(self, number: int) -> None:
        self._waiting.pop(number, None)
        self._tells.pop(number, None)

    def _expect(self, tell: Tell | None) -> tuple[int, asyncio.Future]:
        if self.lost is not None:
            raise self.lost
        number = next(self._numbers)
        answer = asyncio.get_running_loop().create_future()
        # An answer that nobody waits for any more is no error.
        answer.add_done_callback(lambda one: one.cancelled() or one.exception())
        self._waiting[number] = answer
        if tell is not None:
            self._tells[number] = lambda head, body: tell(taken_frame(TOLD, head), body)
        return number, answer

    async def close(self) -> None:
        """End the hand and what it runs; what ended commands left there lives on."""
        self._closed = True
        self.put({"end": True})
        with contextlib.suppress(Exception):
            await self._line.drain()
        reading = [one for one in self._tasks if one is not asyncio.current_task()]
        self._fail(LineError("The line was closed", "closed"))
        await self._line.close()
        for task in reading:
            task.cancel()

    # -- what comes from there --------------------------------------------

    async def _read(self) -> None:
        try:
            while True:
                head, body = sizes(await self._line.read(SIZES.size))
                got = parsed(await self._line.read(head))
                self._heard = time.monotonic()
                self._take(got, await self._line.read(body) if body else b"")
        except EOFError:
            self._fail(await self._line.why())
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            RecursionError,
        ) as error:
            self._fail(LineError(f"The other side does not speak as KT does: {error}"))
        await self._line.close()

    def _take(self, head: dict[str, Any], body: bytes) -> None:
        if "from" in head:
            if (tell := self._tells.get(head["from"])) is not None:
                tell(head.get("frame") or {}, body)
        elif "want" in head:
            if len(self._tasks) > MOST_WANTED:
                raise ValueError("it asks for modules without end")
            self.start(self._give(str(head["want"])))
        elif "ready" in head:
            self.about = taken_frame(ABOUT, head["ready"])
            if not self._ready.done():
                self._ready.set_result(None)
        elif (answer := self._waiting.get(head.get("id"))) and not answer.done():
            if "error" in head:
                answer.set_exception(_error(head["error"]))
            elif head.get("stopped"):
                answer.set_exception(ThereError("It was stopped there", "Stopped"))
            elif head.get("data"):
                answer.set_result({**dict(head["result"]), "data": body})
            else:
                answer.set_result(body if head.get("bytes") else head.get("result"))

    async def _give(self, name: str) -> None:
        """Send a module that the other side misses, with what it imports.

        One after the other: what an answer leaves out as sent is there by then.
        """
        async with self._giving:
            try:
                found = await asyncio.to_thread(
                    code.sources, (name,), self._sent, self.packages
                )
            except LookupError as error:
                said = str(error)
                logger.debug("A module was not sent", module_name=name, error=said)
                found = {}
            logger.debug("Modules asked for", module_name=name, count=len(found))
            self.put({"module": name}, await asyncio.to_thread(code.packed, found))

    async def _ping(self) -> None:
        while self.alive:
            await asyncio.sleep(PING_S)
            if time.monotonic() - self._heard > SILENCE_S:
                self._fail(LineError("There is no sign from there any more", "closed"))
                await self._line.close()
                return
            self.put({"ping": 1})

    def _fail(self, reason: LineError) -> None:
        if self.lost is not None:
            return
        self.lost = reason
        if not self._ready.done():
            self._ready.set_exception(reason)
        for answer in list(self._waiting.values()):
            if not answer.done():
                answer.set_exception(
                    LineLostError(str(reason), reason.code, do=reason.do)
                )
        if self.on_lost is not None and not self._closed:
            self.on_lost(reason)


def _error(told: Any) -> Exception:
    """What failed there as an exception of here, where that is one people handle."""
    told = told if isinstance(told, dict) else {}
    text, kind = str(told.get("text") or "It failed")[:MOST_REASON], told.get("kind")
    if kind == "WorkspaceFileError":
        return WorkspaceFileError(str(told.get("code") or "missing")[:40], text)
    known = next((one for one in _ERRORS if one.__name__ == kind), None)
    return known(text) if known else ThereError(text, str(kind or "")[:80])


__all__ = ["Link", "LinkStream"]
