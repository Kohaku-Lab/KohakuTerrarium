"""How much of a large file is on the way at once, so that other messages get through."""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any
from weakref import WeakKeyDictionary

# One message on a connection; base64 and its envelope come on top.
PIECE_BYTES = 256 * 1024
_MOST_ON_THE_WAY = 4 * PIECE_BYTES
_FEWEST_ON_THE_WAY = 8 * 1024

# How long a piece may wait behind others on the line.
_WAIT_SECONDS = 0.4

# What comes last goes in pieces that keep the line busy about this long.
_LAST_SECONDS = 0.1
_SMALLEST_LAST = 4 * 1024
# One piece in so many is a smallest one, which tells how quick the line is now.
_MEASURED_EVERY = 16


class Pace:
    """Shared by all files that go one way over one connection.

    ``take`` waits for room and says how many bytes the next piece may have, which
    is ``size`` when the caller needs just that; ``done`` follows with when it was
    taken. The room begins with one small piece, whose time is that of the line itself,
    grows while the answers come as quickly and shrinks when pieces queue up.
    """

    def __init__(self) -> None:
        self._room = _FEWEST_ON_THE_WAY
        self._on_the_way = 0
        self._quickest = float("inf")
        self._waiting: deque[tuple[asyncio.Future[int], int]] = deque()

    @property
    def piece(self) -> int:
        """Bytes of a piece that fits the line now."""
        return min(PIECE_BYTES, self._room)

    async def take(self, size: int = 0) -> int:
        """Room for one piece, in bytes."""
        turn = asyncio.get_running_loop().create_future()
        self._waiting.append((turn, size))
        self._let_in()
        try:
            return await turn
        except asyncio.CancelledError:
            if turn.done() and not turn.cancelled():
                self.give_back(turn.result())
            raise

    def done(self, size: int, taken_at: float) -> None:
        """Give back the room of a piece that was answered, or lost."""
        took = time.monotonic() - taken_at
        # The smallest piece waited for nothing: so quick is the line now.
        alone = self._room == _FEWEST_ON_THE_WAY and self._on_the_way == size
        self._quickest = took if alone else min(self._quickest, took)
        waited = took - self._quickest
        if waited > _WAIT_SECONDS:
            self._room = max(_FEWEST_ON_THE_WAY, self._room * 3 // 4)
        elif waited < _WAIT_SECONDS / 2:
            self._room = min(_MOST_ON_THE_WAY, self._room + size)
        self.give_back(size)

    def give_back(self, size: int) -> None:
        """Give back room that was not used."""
        self._on_the_way -= size
        self._let_in()

    def _let_in(self) -> None:
        """Give the first who wait their room, as far as there is any."""
        while self._waiting:
            size = self._waiting[0][1] or self.piece
            if self._on_the_way and self._on_the_way + size > self._room:
                return
            turn, _ = self._waiting.popleft()
            if not turn.cancelled():
                self._on_the_way += size
                turn.set_result(size)


class LastInLine:
    """What nobody waits for, one small piece at a time.

    A message that is sent meanwhile waits behind one piece at most. The pieces grow
    until they take noticeably longer than the last of the smallest ones did.
    """

    def __init__(self) -> None:
        self._turn = asyncio.Lock()
        self._size = _SMALLEST_LAST
        self._quickest = float("inf")
        self._sent = 0
        self._link: Any = None

    async def send(
        self, link: Any, send: Callable[[int], Awaitable[tuple[int, Any]]]
    ) -> Any:
        """Have ``send`` send up to the bytes it is given, and return its answer.

        It returns how many it sent as well. ``link`` tells one connection from the next.
        """
        async with self._turn:
            if link != self._link:
                self._link, self._size = link, _SMALLEST_LAST
                self._quickest = float("inf")
            self._sent += 1
            measures = self._sent % _MEASURED_EVERY == 0
            room = _SMALLEST_LAST if measures else self._size
            began = time.monotonic()
            sent, answer = await send(room)
            took = time.monotonic() - began
            smallest = room == _SMALLEST_LAST
            self._quickest = took if smallest else min(self._quickest, took)
            longer = took - self._quickest
            if room != self._size:
                return answer
            if longer > 1.5 * _LAST_SECONDS:
                self._size = max(_SMALLEST_LAST, room // 2)
            elif longer < 0.5 * _LAST_SECONDS and sent == room:
                self._size = min(PIECE_BYTES, room * 2)
            return answer


_PACES: WeakKeyDictionary[object, dict[str, Pace]] = WeakKeyDictionary()


def pace_to(node: object, target: str) -> Pace:
    """The pace of everything ``node`` sends to the machine ``target``.

    Who asks another machine for files names that way by its own ``target``.
    """
    return _PACES.setdefault(node, {}).setdefault(target, Pace())


_LAST: WeakKeyDictionary[object, dict[str, LastInLine]] = WeakKeyDictionary()


def last_to(node: object, target: str) -> LastInLine:
    """The one line of everything ``node`` sends to ``target`` last."""
    return _LAST.setdefault(node, {}).setdefault(target, LastInLine())


__all__ = ["PIECE_BYTES", "LastInLine", "Pace", "last_to", "pace_to"]
