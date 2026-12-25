"""The sound of several programs as one, and pieces put in their place by their time.

Importing this works on every system.
"""

import time
from array import array
from collections.abc import Callable
from itertools import zip_longest
from typing import Protocol

from kohakuterrarium.computer.sound.takes import FRAME_BYTES, RATE, SoundError

# A system gives nothing while nothing plays; after so long that counts as silence.
SILENT_S = 0.1
# Two pieces that lie closer together than this follow each other.
GAP_S = 0.02
# How often it is looked for programs that were started since.
LOOK_EVERY_S = 0.25
_PIECE_S = 0.05
_LOUDEST = 32_767

Clock = Callable[[], float]


class ProgramEndedError(SoundError):
    """The program was gone before its sound could be asked for."""


class Timeline:
    """Puts pieces one after the other, and silence where none was given."""

    def __init__(self, clock: Clock = time.perf_counter) -> None:
        self._clock = clock
        # up to when there is sound or silence
        self.until = clock()

    def placed(self, sound: bytes, begins: float | None = None) -> bytes:
        """``sound`` with the silence before it; without a time it follows at once."""
        before = b""
        if begins is not None and begins - self.until > GAP_S:
            before = self._silence(begins)
        self.until += len(sound) / FRAME_BYTES / RATE
        return before + sound

    def quiet(self) -> bytes:
        """The silence of now, when nothing has come for a while; else nothing."""
        if self._clock() - self.until <= SILENT_S:
            return b""
        return self._silence(self._clock() - SILENT_S / 2)

    def _silence(self, until: float) -> bytes:
        frames = max(0, round((until - self.until) * RATE))
        self.until += frames / RATE
        return bytes(frames * FRAME_BYTES)


class Program(Protocol):
    """What one program plays; used in one thread."""

    # up to when there is sound or silence, on the clock of the mix
    until: float

    def take(self) -> bytes:
        """What came since the last call; empty when there is nothing yet."""
        ...

    def close(self) -> None: ...


class Mixed:
    """The ``Source`` of all that ``needed`` names, those too that are named later.

    ``needed`` is asked with the ones that are open now, and ``open_program`` opens one.
    """

    def __init__(
        self,
        needed: Callable[[set[int]], set[int]],
        open_program: Callable[[int], Program],
    ) -> None:
        self._needed = needed
        self._open_program = open_program
        self._clock = time.perf_counter
        self._began = self._clock()
        self._given = 0
        self._looked = float("-inf")
        self._open: dict[int, Program] = {}
        # what came of each and is not given yet, and the frame it begins at
        self._held: dict[int, tuple[int, bytearray]] = {}
        try:
            self._look()
        except Exception:
            self.close()
            raise

    def read(self) -> bytes:
        while True:
            self._look()
            for number, program in self._open.items():
                while piece := program.take():
                    self._held[number][1].extend(piece)
            there = min(map(self._end_of, self._open), default=self._by_the_clock())
            if there - self._given >= _PIECE_S * RATE:
                return self._mixed(there)
            time.sleep(_PIECE_S / 4)

    def close(self) -> None:
        while self._open:
            self._open.popitem()[1].close()

    def _by_the_clock(self) -> int:
        return round((self._clock() - self._began) * RATE)

    def _end_of(self, number: int) -> int:
        begins, held = self._held[number]
        return begins + len(held) // FRAME_BYTES

    def _look(self) -> None:
        if self._clock() - self._looked < LOOK_EVERY_S:
            return
        self._looked = self._clock()
        needed = self._needed(set(self._open))
        for number in set(self._open) - needed:
            self._open.pop(number).close()
            del self._held[number]
        for number in needed - set(self._open):
            try:
                program = self._open_program(number)
            except ProgramEndedError:
                continue
            begins = round((program.until - self._began) * RATE)
            self._open[number] = program
            self._held[number] = (max(begins, self._given), bytearray())

    def _mixed(self, until: int) -> bytes:
        """The sound of all from what was given last to the frame ``until``."""
        size = (until - self._given) * FRAME_BYTES
        pieces = []
        for number, (begins, held) in self._held.items():
            before = max(0, begins - self._given) * FRAME_BYTES
            piece = held[: max(0, size - before)]
            del held[: len(piece)]
            self._held[number] = (begins + len(piece) // FRAME_BYTES, held)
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


def from_floats(sound: bytes) -> bytes:
    """Samples of 32 bit, from -1 to 1, as those of 16 bit."""
    if not any(sound):
        return bytes(len(sound) // 2)
    loud = (round(one * _LOUDEST) for one in array("f", sound))
    return array("h", (max(-_LOUDEST, min(_LOUDEST, one)) for one in loud)).tobytes()


__all__ = ["Mixed", "Program", "ProgramEndedError", "Timeline", "from_floats"]
