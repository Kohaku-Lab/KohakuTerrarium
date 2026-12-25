"""Whether a phone shows what was typed or pressed."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from PIL import Image

from kohakuterrarium.computer.android.live.call import CallError
from kohakuterrarium.computer.android.live.view import PhoneView
from kohakuterrarium.computer.shared import effect
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FIRST_S = 1.0
# At half its size a caret that blinks is thinner than a letter.
PART = 2

Whole = Callable[[], Awaitable[Image.Image]]


class PhoneEffect:
    """Looks before a step and after it, through a picture stream of its own.

    Without a stream ``whole`` gives the pictures, which takes much longer.
    """

    def __init__(self, view: PhoneView, whole: Whole) -> None:
        self._view = view
        self._whole = whole
        self._streams = True
        self._fit = (0, 0)

    async def look(self, size: tuple[int, int]) -> Image.Image:
        """What a phone of ``size`` shows now."""
        if self._streams:
            try:
                self._fit = (size[0] // PART, size[1] // PART)
                now = await self._view.picture(fresh=True, fit=self._fit, wait=FIRST_S)
                if now is not None:
                    return now
            except CallError as exc:
                logger.debug("Pictures of the phone one by one", reason=str(exc))
            self._streams = False
        return (await self._whole()).reduce(PART)

    async def shows(
        self, step: dict[str, Any], before: Image.Image, seconds: float
    ) -> bool:
        """Wait until the phone shows an effect of ``step``, for ``seconds`` at most."""
        clock = asyncio.get_running_loop().time
        until = clock() + seconds
        while True:
            left = until - clock()
            now = await self._next(max(0.0, left))
            if now is not None and effect.seen(step, before, now):
                return True
            if left <= 0:
                return False

    async def close(self) -> None:
        await self._view.close()

    async def _next(self, wait: float) -> Image.Image | None:
        """The next picture that differs, within ``wait``."""
        if self._streams:
            try:
                return await self._view.picture(fresh=False, fit=self._fit, wait=wait)
            except CallError as exc:
                logger.debug("Pictures of the phone one by one", reason=str(exc))
                self._streams = False
        await asyncio.sleep(min(wait, effect.LOOK_EVERY_S))
        return (await self._whole()).reduce(PART)
