"""Machines that called KT, and the lines they lend."""

import asyncio
from collections import deque
from collections.abc import Collection
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.place import Place
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Pipe(Protocol):
    """What carries the bytes of a caller, such as a WebSocket."""

    async def send(self, data: bytes) -> None: ...

    async def close(self, code: int) -> None: ...


# How KT ends the line of a caller: for a while, or for good.
REST, LET_GO = 4000, 4410
# So many bytes of a machine may wait to be read.
MOST_WAITING = 96 * 1024 * 1024
MOST_KNOWN = 200


class CalledLine:
    """The line of a machine that called; its bytes come in through :meth:`feed`."""

    def __init__(self, name: str, pipe: Pipe) -> None:
        self.name, self._pipe = name, pipe
        self._came = asyncio.StreamReader(limit=MOST_WAITING)
        self._waits = 0
        self._out: deque[bytes] = deque()
        self._sending = asyncio.Lock()
        self.over = asyncio.Event()
        self._told = False
        self._draining: asyncio.Future | None = None

    def feed(self, data: bytes) -> None:
        """Bytes of the machine; one that sends more than is read is cut off."""
        self._waits += len(data)
        if self._waits > MOST_WAITING:
            self.end()
        elif not self.over.is_set():
            self._came.feed_data(data)

    def end(self) -> None:
        """The machine is gone."""
        self._came.feed_eof()
        self.over.set()

    async def read(self, size: int) -> bytes:
        try:
            data = await self._came.readexactly(size)
            self._waits -= len(data)
            return data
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
    """The machines that call one account of KT, by name; each waits to be used once.

    A machine says a ``mark`` of its own. ``known`` keeps whose mark a name has, so that
    another machine with that name gets another one: a creature that works at ``ubuntu``
    never wakes up on a second ``ubuntu``.
    """

    def __init__(self, known: dict[str, str] | None = None) -> None:
        self._lines: dict[str, CalledLine] = {}
        self._used: dict[str, Any] = {}
        self.known = known or {}

    def add(
        self,
        line: CalledLine,
        *,
        again: bool = False,
        mark: str = "",
        chosen: bool = False,
        taken: Collection[str] = (),
    ) -> tuple[str, CalledLine | None]:
        """Take in a caller; its name, and a line of the same machine that it replaces.

        ``again``: it comes back under the name it had. ``chosen``: the user gave it
        this name, also when another machine had it before. ``taken`` are names of
        machines that others opened to this account; only one that has the name keeps it.
        """
        name, number, former = line.name, 1, self.line_of(line.name)
        if former is not None and (again or mark) and self.known.get(name) == mark:
            self.drop(former)
        else:
            former = None
        while (
            self.line_of(name) is not None
            or (name in taken and name not in self.known)
            or not (chosen or self.known.get(name, mark) == mark)
        ):
            number += 1
            name = f"{line.name}-{number}"
        line.name = name
        self._lines[name] = line
        self.known.pop(name, None)
        self.known[name] = mark
        for oldest in list(self.known)[:-MOST_KNOWN]:
            del self.known[oldest]
        return name, former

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


_CALLERS: dict[str, Callers] = {}


def _file(whose: str) -> Path:
    return Path(whose or config_path()) / "hypha" / "callers.json"


def callers_of(whose: str) -> Callers:
    """The machines that call the account whose folder is ``whose``; empty for a KT
    without accounts (blocking at the first time)."""
    if whose not in _CALLERS:
        try:
            rows = read_json(_file(whose))
        except (OSError, ValueError):
            rows = {}
        rows = rows if isinstance(rows, dict) else {}
        known = {str(name): str(mark) for name, mark in rows.items()}
        _CALLERS[whose] = Callers(known)
    return _CALLERS[whose]


def keep_known(whose: str, known: dict[str, str]) -> None:
    """Write down which machine has which name (blocking)."""
    try:
        file = _file(whose)
        file.parent.mkdir(parents=True, exist_ok=True)
        write_json(file, known)
    except OSError as error:
        logger.warning("The names of machines were not kept", error=str(error))


async def open_called(place: Place, whose: str) -> CalledLine:
    """The line of a machine that calls ``whose`` KT."""
    return callers_of(whose).take(place.target)


__all__ = [
    "LET_GO",
    "REST",
    "CalledLine",
    "Callers",
    "Pipe",
    "callers_of",
    "keep_known",
    "open_called",
]
