"""The attempt of this KT that a screen can leave and find again.

It runs until it ends, also when the page that began it was closed, sent the user to
another app, or was loaded again. Only :meth:`KeptAttempt.cancel` and a new one stop it.
"""

import asyncio
import secrets
from collections.abc import AsyncIterator
from dataclasses import asdict, replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.studio.setup import state
from kohakuterrarium.studio.setup.connect.request import SIGN_INS, ConnectRequest
from kohakuterrarium.studio.setup.problems import problem
from kohakuterrarium.utils.async_utils import end_tasks

if TYPE_CHECKING:
    from kohakuterrarium.studio.setup.connect.attempt import Attempt

# Those that lead the user away from KT, or take long.
_REMEMBERED = ("program", *SIGN_INS)

_live: "set[KeptAttempt]" = set()


class KeptAttempt:
    """What ``attempt`` has told so far, and what it still tells, for any number of screens."""

    def __init__(self, request: ConnectRequest, attempt: "Attempt | None") -> None:
        self.id = secrets.token_urlsafe(16)
        self.request = request
        self._attempt = attempt
        self._events: list[dict[str, Any]] = []
        self._screens: set[asyncio.Queue[dict[str, Any] | None]] = set()
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def connected(self) -> bool:
        """Whether a model has answered, so that there is nothing to come back to."""
        return bool(self._events) and self._events[-1]["type"] == "done"

    def begin(self) -> None:
        self._task = asyncio.create_task(self._run())
        _live.add(self)

    async def cancel(self) -> None:
        await end_tasks(self._task)

    def paste_code(self, code: str) -> None:
        self._attempt.paste_code(code)

    def view(self) -> dict[str, Any]:
        """What a screen needs to show it again; the key stays here."""
        told = {**asdict(self.request), "key": ""}
        return {"id": self.id, "request": told}

    async def events(self) -> AsyncIterator[dict[str, Any]]:
        """Everything from the beginning on, to the end; leaving stops nothing."""
        screen: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        for event in self._events:
            screen.put_nowait(event)
        if self.running:
            self._screens.add(screen)
        else:
            screen.put_nowait(None)
        try:
            while (event := await screen.get()) is not None:
                yield event
        finally:
            self._screens.discard(screen)

    async def _run(self) -> None:
        try:
            async for event in self._attempt.events():
                self._events.append(event)
                for screen in self._screens:
                    screen.put_nowait(event)
            # It lived to its end, whatever that was.
            await asyncio.to_thread(forget)
        finally:
            _live.discard(self)
            for screen in self._screens:
                screen.put_nowait(None)


def broken_off(kind: str, lang: str) -> KeptAttempt:
    """An attempt that KT did not live to end, as one that failed."""
    name, _, provider = kind.partition(":")
    found = KeptAttempt(ConnectRequest(name, provider), None)
    told = problem("broken_off", "retry", "other_way").problem.view(lang)
    found._events.append({"type": "problem", "problem": told})
    return found


def remembered(request: ConnectRequest) -> str:
    """What ``setup.json`` keeps of ``request`` while it runs; never a key."""
    if request.kind not in _REMEMBERED:
        return ""
    return f"{request.kind}:{request.provider}"


def with_key(request: ConnectRequest, before: KeptAttempt | None) -> ConnectRequest:
    """``request`` of a page that was loaded again, with the key that was typed before."""
    if request.key or before is None or before.id != request.after:
        return request
    return replace(request, key=before.request.key)


def is_connecting() -> bool:
    """Whether a model is being connected now, for which a package may come in."""
    return bool(_live)


async def close() -> None:
    """At the end of KT: break off what runs; ``setup.json`` still names it."""
    await asyncio.gather(*(one.cancel() for one in list(_live)))


def forget() -> None:
    """There is no attempt to come back to."""
    if state.load().trying:
        state.update(trying="")


__all__ = [
    "KeptAttempt",
    "broken_off",
    "close",
    "forget",
    "is_connecting",
    "remembered",
    "with_key",
]
