"""The words of a graph's creatures leave for a client together, some times a second."""

import asyncio
from typing import Any, Protocol

# So long the words after the first ones wait for more.
GATHER_SECONDS = 0.05


class FrameSink(Protocol):
    def put_nowait(self, frame: dict[str, Any]) -> None: ...


class GatheredText:
    """Passes frames on to ``port``, where ``text`` frames wait a moment before they go.

    One that waits may be written on (:meth:`waits`). The first text after a pause goes
    at once. Any other frame goes at once too, behind the texts that wait: no frame
    leaves its place.
    """

    def __init__(self, port: FrameSink) -> None:
        self._port = port
        # By the ``id`` of the frame, in their order.
        self._waiting: dict[int, dict[str, Any]] = {}
        self._timer: asyncio.TimerHandle | None = None
        # The loop's time from which on a text goes at once.
        self._rested = 0.0

    def waits(self, frame: dict[str, Any]) -> bool:
        """Whether ``frame`` is still here."""
        return id(frame) in self._waiting

    def put_nowait(self, frame: dict[str, Any]) -> None:
        if frame.get("type") != "text":
            self.flush()
            self._port.put_nowait(frame)
            return
        self._waiting[id(frame)] = frame
        if self._timer is not None:
            return
        loop = asyncio.get_running_loop()
        if loop.time() >= self._rested:
            self.flush()
        else:
            self._timer = loop.call_at(self._rested, self.flush)

    def flush(self) -> None:
        """Let the texts that wait go."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if not self._waiting:
            return
        waiting, self._waiting = self._waiting, {}
        for frame in waiting.values():
            self._port.put_nowait(frame)
        self._rested = asyncio.get_running_loop().time() + GATHER_SECONDS


__all__ = ["GATHER_SECONDS", "FrameSink", "GatheredText"]
