"""Whether somebody asks the server for something just now, for work that can wait, and
when a request may have changed something."""

import time
from collections.abc import Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send

# A page asks for one thing after another; so long after an answer it still does.
LATELY_SECONDS = 1.0
_READING = {"GET", "HEAD", "OPTIONS"}


class Asked:
    """The requests that wait for an answer, and when the last answer went out."""

    def __init__(self) -> None:
        self._waiting = 0
        self._answered = float("-inf")
        # Called once a request that may have changed something is done.
        self.on_change: list[Callable[[], None]] = []

    @property
    def waits(self) -> bool:
        """Whether a request waits for its answer."""
        return bool(self._waiting)

    @property
    def lately(self) -> bool:
        """Whether a request waits, or got its answer a moment ago."""
        return bool(self._waiting) or time.monotonic() - self._answered < LATELY_SECONDS

    def begins(self) -> None:
        self._waiting += 1

    def ends(self) -> None:
        self._waiting -= 1
        self._answered = time.monotonic()

    def changed(self) -> None:
        for tell in tuple(self.on_change):
            tell()


class AskedMiddleware:
    """Notes every HTTP request in ``asked`` until its answer begins, and the end of one
    that was not refused and does more than read."""

    def __init__(self, app: ASGIApp, asked: Asked) -> None:
        self._app = app
        self._asked = asked

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        waits, refused = True, True

        def answered() -> None:
            nonlocal waits
            if waits:
                waits = False
                self._asked.ends()

        async def noted(message: Message) -> None:
            nonlocal refused
            if message["type"] == "http.response.start":
                refused = message["status"] >= 400
            answered()
            await send(message)

        self._asked.begins()
        try:
            await self._app(scope, receive, noted)
        finally:
            answered()
            if not refused and scope["method"] not in _READING:
                self._asked.changed()


__all__ = ["Asked", "AskedMiddleware"]
