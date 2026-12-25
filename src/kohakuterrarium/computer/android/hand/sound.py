"""What the apps of a phone play, over a connection of its own."""

import asyncio
import struct
from contextlib import suppress

from kohakuterrarium.computer.android.hand.server import Started, started
from kohakuterrarium.computer.android.phone.adb import Phone
from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.sound.recording import Heard, heard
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


class PhoneRecording:
    """One recording; the phone sends silence too."""

    def __init__(self, connection: Started, seconds: float) -> None:
        self._program, self._reader, self._writer = connection
        self._wanted = max(1, round(seconds * RATE)) * FRAME_BYTES
        self._sound = bytearray()
        # what the clock of the phone shows at the end of the sound
        self._until = 0.0
        self._begun = asyncio.Event()
        self._receiving = asyncio.create_task(self._receive())

    @classmethod
    async def begin(cls, phone: Phone, seconds: float) -> "PhoneRecording":
        recording = cls(await started(phone, OPTIONS), seconds)
        try:
            await asyncio.wait_for(recording._begun.wait(), BEGINS_S)
        except asyncio.TimeoutError:
            pass
        except asyncio.CancelledError:
            await recording.drop()
            raise
        if not recording._sound:
            await recording.drop()
            raise ScreenError(NO_SOUND)
        return recording

    async def left(self) -> float:
        if self._receiving.done():
            return 0.0
        return max(1, self._wanted - len(self._sound)) / (RATE * FRAME_BYTES)

    async def end(self) -> Heard:
        await self.drop()
        sound = bytes(self._sound[: self._wanted])
        return await asyncio.to_thread(heard, sound)

    async def drop(self) -> None:
        self._receiving.cancel()
        await asyncio.wait({self._receiving})
        self._writer.close()
        self._program.close()

    async def _receive(self) -> None:
        try:
            with suppress(OSError, EOFError):
                if await self._reader.readexactly(len(KIND)) != KIND:
                    return
                while len(self._sound) < self._wanted:
                    self._take(await self._piece())
                    self._begun.set()
        finally:
            self._begun.set()

    async def _piece(self) -> tuple[float, bytes]:
        """The next piece with its time; silence when the phone sends nothing."""
        coming = asyncio.ensure_future(self._reader.readexactly(HEAD.size))
        try:
            while self._sound and not coming.done():
                await asyncio.wait({coming}, timeout=QUIET_S)
                if not coming.done():
                    self._silence(QUIET_S)
                    if len(self._sound) >= self._wanted:
                        return self._until, b""
            at, size = HEAD.unpack(await coming)
        finally:
            coming.cancel()
        return (at & TIME) / 1_000_000, await self._reader.readexactly(size)

    def _take(self, piece: tuple[float, bytes]) -> None:
        begins, sound = piece
        if not self._sound:
            self._until = begins
        elif begins - self._until > GAP_S:
            self._silence(begins - self._until)
        self._sound += sound
        self._until += len(sound) / FRAME_BYTES / RATE

    def _silence(self, seconds: float) -> None:
        frames = round(seconds * RATE)
        missing = (self._wanted - len(self._sound)) // FRAME_BYTES
        frames = min(frames, max(0, missing))
        self._sound += bytes(frames * FRAME_BYTES)
        self._until += frames / RATE


__all__ = ["PhoneRecording"]
