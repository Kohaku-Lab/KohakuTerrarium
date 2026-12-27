"""Machines that called KT, and the lines they lend."""

import asyncio
from collections import deque
from typing import Any, Protocol

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.place import Place


class Pipe(Protocol):
    """What carries the bytes of a caller, such as a WebSocket."""

    async def send(self, data: bytes) -> None: ...

    async def close(self, code: int) -> None: ...


# How KT ends the line of a caller: for a while, or for good.
REST, LET_GO = 4000, 4410


class CalledLine:
    """The line of a machine that called; its bytes come in through :meth:`feed`."""

    def __init__(self, name: str, pipe: Pipe) -> None:
        self.name, self._pipe = name, pipe
        self._came = asyncio.StreamReader(limit=64 * 1024 * 1024)
        self._out: deque[bytes] = deque()
        self._sending = asyncio.Lock()
        self.over = asyncio.Event()
        self._told = False
        self._draining: asyncio.Future | None = None

    def feed(self, data: bytes) -> None:
        """Bytes of the machine."""
        self._came.feed_data(data)

    def end(self) -> None:
        """The machine is gone."""
        self._came.feed_eof()
        self.over.set()

    async def read(self, size: int) -> bytes:
        try:
            return await self._came.readexactly(size)
        except asyncio.IncompleteReadError:
            raise EOFError from None

    def write(self, data: bytes) -> None:
        self._out.append(data)
        if len(self._out) == 1:
            self._draining = asyncio.ensure_future(self.drain())

    async def drain(self) -> None:
        async with self._sending:
            while self._out and not self.over.is_set():
                data = b"".join(self._out)
                self._out.clear()
                try:
                    await self._pipe.send(data)
                except (OSError, RuntimeError):
                    self.over.set()

    async def close(self) -> None:
        """End this line; the machine calls again at once and waits."""
        await self.let_go(REST)

    async def let_go(self, code: int = LET_GO) -> None:
        """End the line with ``code``, which tells the machine whether to come back."""
        if not self._told:
            self._told = True
            self.over.set()
            await self._pipe.close(code)

    async def why(self) -> LineError:
        return LineError(f"{self.name} does not call any more", "not_calling")


class Callers:
    """The machines that call KT now, by name; each waits to be used once."""

    def __init__(self) -> None:
        self._lines: dict[str, CalledLine] = {}
        self._used: dict[str, Any] = {}

    def add(self, line: CalledLine, *, again: bool = False) -> str:
        """Take in a caller under a name of its own; one that comes ``again`` takes the
        place of its former line."""
        name, number = line.name, 1
        if again and (former := self.line_of(name)) is not None:
            former.end()
            self.drop(former)
        while name in self._lines or name in self._used:
            number += 1
            name = f"{line.name}-{number}"
        line.name = name
        self._lines[name] = line
        return name

    def drop(self, line: CalledLine) -> None:
        """Forget a caller that is gone."""
        for known in (self._lines, self._used):
            if known.get(line.name) is line:
                del known[line.name]

    def take(self, name: str) -> CalledLine:
        """The line of a caller, for the one link over it."""
        line = self._lines.pop(name, None)
        if line is None or line.over.is_set():
            raise LineError(
                f"{name} does not call KT now. Paste the line there again",
                "not_calling",
            )
        self._used[name] = line
        return line

    def names(self) -> list[str]:
        """The machines that call now."""
        return sorted({*self._lines, *self._used})

    def line_of(self, name: str) -> CalledLine | None:
        """The line of a caller, used or not."""
        return self._lines.get(name) or self._used.get(name)


CALLERS = Callers()


async def open_called(place: Place) -> CalledLine:
    """The line of a machine that calls."""
    return CALLERS.take(place.target)


__all__ = [
    "CALLERS",
    "LET_GO",
    "REST",
    "CalledLine",
    "Callers",
    "Pipe",
    "open_called",
]
