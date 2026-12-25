"""Recordings that the program beside a screen makes, each in a thread of its own.

Only the standard library is used, as this also runs inside a desk.
"""

import base64
import tempfile
import threading
from collections.abc import Callable
from itertools import count
from typing import Any, Protocol

RATE, CHANNELS, SAMPLE_BYTES = 48_000, 2, 2
FRAME_BYTES = CHANNELS * SAMPLE_BYTES
# How long a desk has to give the first sound, silence too.
BEGINS_S = 10.0
ENDS_S = 5.0
# What one answer brings of a recording.
PIECE_BYTES = 8 * 1024 * 1024


class SoundError(Exception):
    """The sound of this desk cannot be recorded; the text says why."""


class Source(Protocol):
    """What plays, as 16 bit stereo at 48 kHz; also what is silent takes its time."""

    def read(self) -> bytes:
        """The next piece, which is waited for; empty once no more comes."""
        ...

    def close(self) -> None: ...


class Take:
    """One recording; it begins with the first sound that ``source`` gives."""

    def __init__(self, source: Callable[[], Source], seconds: float) -> None:
        self._source = source
        self._wanted = max(1, round(seconds * RATE)) * FRAME_BYTES
        self._held = tempfile.TemporaryFile()
        self._size = 0
        self._fault = ""
        self._begun, self._over = threading.Event(), threading.Event()
        self._cut = threading.Event()
        self._writing = threading.Lock()
        threading.Thread(target=self._record, daemon=True).start()

    def begin(self) -> None:
        """Wait until it records; raises ``SoundError`` when it does not come to that."""
        self._begun.wait(BEGINS_S)
        if not self._size:
            self.drop()
            raise SoundError(self._fault or "this desk gives no sound")

    @property
    def left(self) -> float:
        """The seconds that are still to come."""
        if self._over.is_set():
            return 0.0
        return max(1, self._wanted - self._size) / (RATE * FRAME_BYTES)

    def cut(self) -> None:
        """End it now with what there is."""
        self._cut.set()
        self._over.wait(ENDS_S)

    def piece(self, at: int) -> bytes:
        """The sound from the byte ``at`` on; empty at the end."""
        with self._writing:
            if self._held.closed:
                return b""
            self._held.seek(at)
            return self._held.read(PIECE_BYTES)

    def drop(self) -> None:
        self.cut()
        with self._writing:
            self._held.close()

    def _record(self) -> None:
        source = None
        try:
            source = self._source()
            while self._size < self._wanted and not self._cut.is_set():
                if not (piece := source.read()):
                    break
                self._write(piece[: self._wanted - self._size])
                self._begun.set()
        except Exception as exc:
            self._fault = str(exc) or type(exc).__name__
        finally:
            if source is not None:
                source.close()
            self._over.set()
            self._begun.set()

    def _write(self, piece: bytes) -> None:
        with self._writing:
            if not self._held.closed:
                self._held.seek(self._size)
                self._held.write(piece)
                self._size += len(piece)


class Takes:
    """The recordings of one connection, asked for by their number."""

    def __init__(self, source: Callable[[], Source]) -> None:
        self._source = source
        self._numbers = count(1)
        self._there: dict[int, Take] = {}

    def answer(self, request: dict[str, Any]) -> dict[str, Any]:
        """Do ``listen``, ``listening`` or ``heard``; raises ``SoundError``."""
        if request["op"] == "listen":
            take = Take(self._source, request["seconds"])
            take.begin()
            self._there[number := next(self._numbers)] = take
            return {"take": number}
        if (take := self._there.get(request["take"])) is None:
            raise SoundError("this recording is not there any more")
        if request["op"] == "listening":
            if request.get("drop"):
                self._there.pop(request["take"]).drop()
            elif request.get("cut"):
                take.cut()
            return {"left": take.left}
        piece = take.piece(request["at"])
        if not piece:
            self._there.pop(request["take"]).drop()
        return {"data": base64.b64encode(piece).decode("ascii")}

    def close(self) -> None:
        while self._there:
            self._there.popitem()[1].drop()
