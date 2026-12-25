"""What the apps of a phone play, over a connection of its own."""

import asyncio
import struct
from contextlib import suppress

from kohakuterrarium.computer.android.hand.server import Started, started
from kohakuterrarium.computer.android.phone.adb import Phone
from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.sound.recording import Heard, heard
from kohakuterrarium.computer.sound.live import KEPT_BYTES, LEAST_BYTES, WAIT_S
from kohakuterrarium.computer.sound.takes import FRAME_BYTES, RATE

# 16 bit stereo at 48 kHz, as every place gives it.
OPTIONS = "video=false control=false audio=true audio_source=output audio_codec=raw"
KIND = b"\0raw"
# Before each piece: its time in microseconds, with two marks in it, and its size.
HEAD = struct.Struct(">QI")
TIME = (1 << 61) - 1
BEGINS_S = 10.0
# A phone that sends nothing for so long is silent; two pieces this near are one.
QUIET_S, GAP_S = 0.5, 0.05
NO_SOUND = "the phone gives no sound"


class PhoneSound:
    """What comes from the phone, silence too, until ``_room`` has no more."""

    def __init__(self, connection: Started) -> None:
        self._program, self._reader, self._writer = connection
        self._sound = bytearray()
        # what the clock of the phone shows at the end of the sound
        self._until = 0.0
        self._begun = asyncio.Event()
        self._receiving = asyncio.create_task(self._receive())

    async def begun(self) -> None:
        """Wait for the first sound; raises, and ends it, when there is none."""
        try:
            await asyncio.wait_for(self._begun.wait(), BEGINS_S)
        except asyncio.TimeoutError:
            pass
        except asyncio.CancelledError:
            await self.close()
            raise
        if not self._sound:
            await self.close()
            raise ScreenError(NO_SOUND)

    async def close(self) -> None:
        self._receiving.cancel()
        await asyncio.wait({self._receiving})
        self._writer.close()
        self._program.close()

    @property
    def _room(self) -> int:
        """The bytes that are still wanted."""
        raise NotImplementedError

    async def _receive(self) -> None:
        try:
            with suppress(OSError, EOFError):
                if await self._reader.readexactly(len(KIND)) != KIND:
                    return
                while self._room > 0:
                    self._take(await self._piece())
                    self._begun.set()
                    self._came()
        finally:
            self._begun.set()
            self._came()

    def _came(self) -> None:
        """Something came, or nothing more will."""

    async def _piece(self) -> tuple[float, bytes]:
        """The next piece with its time; silence when the phone sends nothing."""
        coming = asyncio.ensure_future(self._reader.readexactly(HEAD.size))
        try:
            while self._begun.is_set() and not coming.done():
                await asyncio.wait({coming}, timeout=QUIET_S)
                if not coming.done():
                    self._silence(QUIET_S)
                    self._came()
                    if self._room <= 0:
                        return self._until, b""
            at, size = HEAD.unpack(await coming)
        finally:
            coming.cancel()
        return (at & TIME) / 1_000_000, await self._reader.readexactly(size)

    def _take(self, piece: tuple[float, bytes]) -> None:
        begins, sound = piece
        if not self._begun.is_set():
            self._until = begins
        elif begins - self._until > GAP_S:
            self._silence(begins - self._until)
        self._sound += sound
        self._until += len(sound) / FRAME_BYTES / RATE

    def _silence(self, seconds: float) -> None:
        frames = min(round(seconds * RATE), max(0, self._room // FRAME_BYTES))
        self._sound += bytes(frames * FRAME_BYTES)
        self._until += frames / RATE


class PhoneRecording(PhoneSound):
    """A recording of so many seconds."""

    def __init__(self, connection: Started, seconds: float) -> None:
        self._wanted = max(1, round(seconds * RATE)) * FRAME_BYTES
        super().__init__(connection)

    @classmethod
    async def begin(cls, phone: Phone, seconds: float) -> "PhoneRecording":
        recording = cls(await started(phone, OPTIONS), seconds)
        await recording.begun()
        return recording

    async def left(self) -> float:
        if self._receiving.done():
            return 0.0
        return max(1, self._room) / (RATE * FRAME_BYTES)

    async def end(self) -> Heard:
        await self.close()
        sound = bytes(self._sound[: self._wanted])
        return await asyncio.to_thread(heard, sound)

    async def drop(self) -> None:
        await self.close()

    @property
    def _room(self) -> int:
        return self._wanted - len(self._sound)


class PhoneHearing(PhoneSound):
    """What plays now; what is not asked for in time is left out."""

    def __init__(self, connection: Started) -> None:
        self._news = asyncio.Event()
        super().__init__(connection)

    @classmethod
    async def begin(cls, phone: Phone) -> "PhoneHearing":
        hearing = cls(await started(phone, OPTIONS))
        await hearing.begun()
        return hearing

    async def next(self) -> bytes:
        until = asyncio.get_running_loop().time() + WAIT_S
        while len(self._sound) < LEAST_BYTES and not self._receiving.done():
            left = until - asyncio.get_running_loop().time()
            self._news.clear()
            try:
                await asyncio.wait_for(self._news.wait(), max(0.0, left))
            except asyncio.TimeoutError:
                break
        if not self._sound and self._receiving.done():
            raise ScreenError(NO_SOUND)
        sound = bytes(self._sound)
        self._sound.clear()
        return sound

    def _silence(self, seconds: float) -> None:
        """Passes by itself for one who hears it live."""
        self._until += seconds

    def _came(self) -> None:
        del self._sound[:-KEPT_BYTES]
        self._news.set()

    @property
    def _room(self) -> int:
        return KEPT_BYTES


__all__ = ["PhoneHearing", "PhoneRecording"]
