"""The live picture of a phone: every change as it comes, turned as the phone is."""

import asyncio
import math
import re
from contextlib import suppress

from PIL import Image

from kohakuterrarium.computer.android.live.call import Call, CallError
from kohakuterrarium.computer.android.live.door import find_door
from kohakuterrarium.computer.android.live.messages import (
    COLOURS,
    STREAM_PATH,
    Shot,
    shot,
    wanted,
)
from kohakuterrarium.computer.android.phone.running import RunningPhone
from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.shared.picture import for_a_person

# The emulator gives the panel of the phone, on which a turned app lies on its side.
TURN = "dumpsys window displays | grep -m1 -oE 'mRotation=ROTATION_[0-9]+'"
UPRIGHT = {
    90: Image.Transpose.ROTATE_90,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_270,
}
# While pictures come, the phone is asked this often how it is turned.
TURN_EVERY_S = 0.3
TURN_S = 5.0
# After a pause one old picture may lie ready, with the newest right behind it.
AT_ONCE_S, NEWEST_S = 0.05, 0.15
LARGEST = 4096 * 4096
HEAD_ROOM = 1024

Fit = tuple[int, int] | None


class PhoneView:
    """One viewer. While it asks for no picture, the emulator makes none for it."""

    def __init__(self, running: RunningPhone) -> None:
        self._running = running
        self._call: Call | None = None
        self._fit: Fit = None
        self._coming: asyncio.Task | None = None
        self._shot: Shot | None = None
        self._asking: asyncio.Task | None = None
        self._ask_at: float | None = None
        # by how many degrees the phone is turned
        self.turned = 0

    async def next(
        self, *, fresh: bool, fit: Fit, quality: int, wait: float
    ) -> bytes | None:
        """As :meth:`picture`, as a JPEG no larger than ``fit``."""
        if not await self._come(fresh, fit, wait):
            return None
        return await asyncio.to_thread(
            lambda taken, turned: for_a_person(_upright(taken, turned), fit, quality),
            self._shot,
            self.turned,
        )

    async def picture(
        self, *, fresh: bool, fit: Fit, wait: float
    ) -> Image.Image | None:
        """The screen once it changes, at once when it is ``fresh``.

        Raises ``CallError`` when this emulator gives no pictures.
        """
        if not await self._come(fresh, fit, wait):
            return None
        return await asyncio.to_thread(_upright, self._shot, self.turned)

    async def _come(self, fresh: bool, fit: Fit, wait: float) -> bool:
        """Wait for the picture that is wanted; whether it is there."""
        if self._call is None or fit != self._fit:
            await self._begin(fit)
        elif fresh:
            until = asyncio.get_running_loop().time() + NEWEST_S
            while await self._changed(until, AT_ONCE_S):
                pass
            # a phone that was turned meanwhile begins anew
            if self._shot is not None:
                return True
        until = asyncio.get_running_loop().time() + wait
        return await self._changed(until)

    async def _changed(self, until: float, within: float = math.inf) -> bool:
        """Take the next picture; ``False`` when none came ``within`` some seconds."""
        now = asyncio.get_running_loop().time
        until = min(until, now() + within)
        while True:
            if self._coming is None:
                self._coming = asyncio.create_task(self._call.next())
            if self._ask_at is not None and now() >= self._ask_at:
                self._ask_at = None
                self._asking = asyncio.create_task(self._ask_turn())
            ends = until if self._ask_at is None else min(until, self._ask_at)
            jobs = {job for job in (self._coming, self._asking) if job is not None}
            await asyncio.wait(
                jobs,
                timeout=max(0.0, ends - now()),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if self._asking is not None and self._asking.done():
                turned, self._asking = self._asking.result(), None
                if turned != self.turned:
                    await self._begin(self._fit, turned)
                    continue
            if self._coming.done():
                if await self._arrived():
                    if self._ask_at is None and self._asking is None:
                        self._ask_at = now() + TURN_EVERY_S
                    return True
            elif now() >= until:
                return False

    async def close(self) -> None:
        jobs = [job for job in (self._coming, self._asking) if job is not None]
        self._coming = self._asking = self._ask_at = self._shot = None
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        call, self._call = self._call, None
        if call is not None:
            await call.close()

    async def _begin(self, fit: Fit, turned: int | None = None) -> None:
        """Ask for pictures of another size; the first one comes at once."""
        await self.close()
        self.turned = await self._ask_turn() if turned is None else turned
        door = await asyncio.to_thread(
            find_door, self._running.console, self._running.folder
        )
        if door is None:
            raise CallError("this emulator was started without a door for it")
        box = fit[::-1] if fit is not None and self.turned % 180 else fit
        pixels = box[0] * box[1] if box is not None else LARGEST
        # room for one picture: the next is made when this one was taken
        room = min(pixels, LARGEST) * COLOURS + HEAD_ROOM
        self._fit = fit
        self._call = await Call.start(*door, STREAM_PATH, wanted(box), room)

    async def _arrived(self) -> bool:
        """Take the message that came; whether it is a picture."""
        coming, self._coming = self._coming, None
        try:
            taken = shot(coming.result())
        except CallError:
            await self.close()
            raise
        if taken.whole:
            self._shot = taken
        return taken.whole

    async def _ask_turn(self) -> int:
        with suppress(ScreenError):
            said = await self._running.phone.shell(TURN, timeout=TURN_S)
            if found := re.search(r"\d+", said.text):
                return int(found[0]) % 360
        return self.turned


def _upright(taken: Shot, turned: int) -> Image.Image:
    size = taken.width, taken.height
    image = Image.frombuffer("RGB", size, taken.pixels, "raw", "RGB", 0, 1)
    if turned in UPRIGHT:
        image = image.transpose(UPRIGHT[turned])
    return image
