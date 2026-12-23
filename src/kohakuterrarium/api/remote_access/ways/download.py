"""The download of a way's program: started only when asked for, and followed."""

import asyncio
import threading
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from kohakuterrarium.serving.tunnel.cloudflared.program import (
    CloudflaredProgram,
    ProgramError,
)
from kohakuterrarium.serving.tunnel.cloudflared.release import RELEASE, SOURCE
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_STEPS = 50


class ProgramDownload:
    """Gets one program, once at a time; ``on_change`` tells of each visible step."""

    def __init__(self, program: CloudflaredProgram) -> None:
        self.on_change: Callable[[], None] = lambda: None
        self._program = program
        self._running = False
        self._done = 0
        self._reason: str | None = None

    def status(self) -> dict[str, Any] | None:
        """What to ask the user about; None when nothing has to be downloaded."""
        if self._program.present or not self._program.available:
            return None
        return {
            "name": f"cloudflared {RELEASE}",
            "source": SOURCE,
            "size": self._program.size,
            "done": self._done if self._running else None,
            "reason": self._reason,
        }

    def start(self) -> None:
        """Begin, unless it runs already or there is nothing to get."""
        if self._running or self.status() is None:
            return
        self._running, self._done, self._reason = True, 0, None
        self.on_change()
        loop = asyncio.get_running_loop()
        # A daemon thread: a slow download never holds up the end of the server.
        threading.Thread(
            target=self._get, args=(loop,), name="kt-program-download", daemon=True
        ).start()

    def _get(self, loop: asyncio.AbstractEventLoop) -> None:
        shown = 0

        def progress(done: int, _total: int) -> None:
            nonlocal shown
            step = done * _STEPS // max(self._program.size, 1)
            if step != shown:
                shown = step
                _tell(loop, self._advance, done)

        reason = None
        try:
            self._program.download(progress)
        except ProgramError as exc:
            logger.warning("Program not downloaded", reason=exc.reason, error=str(exc))
            reason = exc.reason
        except Exception:
            logger.exception("Program download failed")
            reason = "download_failed"
        _tell(loop, self._finish, reason)

    def _advance(self, done: int) -> None:
        self._done = done
        self.on_change()

    def _finish(self, reason: str | None) -> None:
        self._running, self._reason = False, reason
        self.on_change()


def _tell(loop: asyncio.AbstractEventLoop, call: Callable[..., None], *args) -> None:
    with suppress(RuntimeError):  # The server ended meanwhile.
        loop.call_soon_threadsafe(call, *args)


__all__ = ["ProgramDownload"]
