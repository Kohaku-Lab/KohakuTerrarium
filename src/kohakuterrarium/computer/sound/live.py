"""What plays on a desk right now, for somebody who hears it live.

Only the standard library is used, as this also runs inside a desk.
"""

import base64
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from kohakuterrarium.computer.sound.takes import (
    BEGINS_S,
    ENDS_S,
    FRAME_BYTES,
    RATE,
    SoundError,
    Source,
)

SECOND = RATE * FRAME_BYTES
# What one answer brings at least, and what waits at most for one who is slow.
LEAST_BYTES = SECOND // 25
KEPT_BYTES = SECOND // 2
# An answer without sound comes after so long, and a listener who asks no more is gone.
WAIT_S, GONE_S = 1.0, 10.0


class Live:
    """The newest sound of one source, for one listener; what came too early is dropped."""

    def __init__(self, source: Callable[[], Source]) -> None:
        self._source = source
        self._news = threading.Condition()
        self._held = bytearray()
        self._begun = self._over = self._ended = False
        self._fault = ""
        self._asked = time.monotonic()
        self._thread = threading.Thread(target=self._follow, daemon=True)
        self._thread.start()

    def next(self) -> bytes:
        """What played since the last call; raises ``SoundError`` once no more comes."""
        with self._news:
            self._asked = time.monotonic()
            wait = WAIT_S if self._begun else BEGINS_S
            self._news.wait_for(
                lambda: self._over or len(self._held) >= LEAST_BYTES, wait
            )
            self._asked = time.monotonic()
            sound = bytes(self._held)
            self._held.clear()
            if not sound and (self._over or not self._begun):
                raise SoundError(self._fault or "this desk gives no sound")
            return sound

    def close(self) -> None:
        self._ended = True
        self._thread.join(ENDS_S)

    def _follow(self) -> None:
        source = None
        try:
            source = self._source()
            while not self._ended and time.monotonic() - self._asked < GONE_S:
                if not (piece := source.read()):
                    break
                with self._news:
                    self._begun = True
                    self._held += piece
                    del self._held[:-KEPT_BYTES]
                    self._news.notify_all()
        except Exception as exc:
            self._fault = str(exc) or type(exc).__name__
        finally:
            if source is not None:
                source.close()
            with self._news:
                self._over = True
                self._news.notify_all()


class Listeners:
    """All who hear one desk live; each asks again and again with its own name."""

    def __init__(self, source: Callable[[], Source]) -> None:
        self._source = source
        self._there: dict[str, Live] = {}
        self._changing = threading.Lock()

    def answer(self, request: dict[str, Any]) -> dict[str, Any]:
        """Do ``hear``, which waits for sound; raises ``SoundError``."""
        who = request["who"]
        with self._changing:
            if request.get("end"):
                live = self._there.pop(who, None)
            elif (live := self._there.get(who)) is None:
                live = self._there[who] = Live(self._source)
        if request.get("end"):
            if live is not None:
                live.close()
            return {}
        try:
            return {"data": base64.b64encode(live.next()).decode("ascii")}
        except SoundError:
            with self._changing:
                self._there.pop(who, None)
            raise

    def serve(
        self, request: dict[str, Any], write: Callable[[dict[str, Any]], None]
    ) -> None:
        """Give ``write`` the answer from another thread, so that nothing waits for it."""

        def work() -> None:
            try:
                said = self.answer(request)
            except Exception as exc:
                said = {"error": str(exc) or type(exc).__name__}
            # whoever asked may have left
            with suppress(OSError, ValueError, RuntimeError):
                write({"id": request["id"], **said})

        threading.Thread(target=work, daemon=True).start()

    def close(self) -> None:
        with self._changing:
            there, self._there = list(self._there.values()), {}
        for live in there:
            live.close()
