"""What the programs of a desk play, without anything else on the same Windows."""

import time
from array import array
from collections.abc import Callable
from itertools import zip_longest

from kohakuterrarium.computer.sound.takes import FRAME_BYTES, RATE
from kohakuterrarium.computer.windows.sound.loopback import Loopback, of_program

# How often it is looked for programs that were started since.
LOOK_EVERY_S = 0.25
_PIECE_S = 0.05
_LOUDEST = 32_767

Programs = Callable[[], set[int]]
Parents = Callable[[], dict[int, int]]


def heard_with(
    chosen: set[int], running: set[int], parents: dict[int, int]
) -> set[int]:
    """Which processes to record, so that each of ``running`` is heard once.

    Windows gives a process together with those it started itself, also once it has
    ended, and not with those that these started. ``chosen`` are recorded already.
    """
    needed = {one for one in chosen if one in running or one in parents.values()}
    for one in sorted(running, key=lambda one: _depth(one, running, parents)):
        if one not in needed and parents.get(one) not in needed:
            needed.add(one)
    return needed


def _depth(process: int, running: set[int], parents: dict[int, int]) -> int:
    depth, seen = 0, {process}
    while (process := parents.get(process, 0)) in running and process not in seen:
        seen.add(process)
        depth += 1
    return depth


class ProgramsSound:
    """The ``Source`` of all ``running`` programs, those too that start meanwhile."""

    def __init__(self, running: Programs, parents: Parents) -> None:
        self._running = running
        self._parents = parents
        self._clock = time.perf_counter
        self._began = self._clock()
        self._given = 0
        self._looked = float("-inf")
        self._open: dict[int, Loopback] = {}
        # what came of each and is not given yet, and the frame it begins at
        self._held: dict[int, tuple[int, bytearray]] = {}
        self._look()

    def read(self) -> bytes:
        while True:
            self._look()
            for process, client in self._open.items():
                while piece := client.take():
                    self._held[process][1].extend(piece)
            there = min(map(self._end_of, self._open), default=self._by_the_clock())
            if there - self._given >= _PIECE_S * RATE:
                return self._mixed(there)
            time.sleep(_PIECE_S / 4)

    def close(self) -> None:
        while self._open:
            self._open.popitem()[1].close()

    def _by_the_clock(self) -> int:
        return round((self._clock() - self._began) * RATE)

    def _end_of(self, process: int) -> int:
        begins, held = self._held[process]
        return begins + len(held) // FRAME_BYTES

    def _look(self) -> None:
        if self._clock() - self._looked < LOOK_EVERY_S:
            return
        self._looked = self._clock()
        needed = heard_with(set(self._open), self._running(), self._parents())
        for process in set(self._open) - needed:
            self._open.pop(process).close()
            del self._held[process]
        for process in needed - set(self._open):
            client = of_program(process)
            begins = round((client.until - self._began) * RATE)
            self._open[process] = client
            self._held[process] = (max(begins, self._given), bytearray())

    def _mixed(self, until: int) -> bytes:
        """The sound of all from what was given last to the frame ``until``."""
        size = (until - self._given) * FRAME_BYTES
        pieces = []
        for process, (begins, held) in self._held.items():
            before = max(0, begins - self._given) * FRAME_BYTES
            piece = held[: max(0, size - before)]
            del held[: len(piece)]
            self._held[process] = (begins + len(piece) // FRAME_BYTES, held)
            if any(piece):
                pieces.append(bytes(before) + piece)
        self._given = until
        if not pieces:
            return bytes(size)
        whole = pieces[0] if len(pieces) == 1 else _sum(pieces)
        return bytes(whole).ljust(size, b"\0")


def _sum(pieces: list[bytes]) -> bytes:
    columns = zip_longest(*(array("h", bytes(one)) for one in pieces), fillvalue=0)
    louder = (max(-_LOUDEST, min(_LOUDEST, sum(column))) for column in columns)
    return array("h", louder).tobytes()


__all__ = ["ProgramsSound", "heard_with"]
