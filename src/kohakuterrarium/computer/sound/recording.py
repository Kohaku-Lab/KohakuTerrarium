"""A recording of what plays on a desk, as a list of steps asks for it."""

import asyncio
import base64
import io
import wave
from contextlib import suppress
from dataclasses import dataclass
from itertools import count
from typing import Protocol, runtime_checkable

from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.sound.takes import (
    CHANNELS,
    FRAME_BYTES,
    RATE,
    SAMPLE_BYTES,
)
from kohakuterrarium.screen.source import Hearing

_listeners = count(1)


@dataclass(frozen=True)
class Heard:
    """What was recorded, as a WAV file."""

    wav: bytes
    seconds: float


class Recording(Protocol):
    """One that has begun and goes on by itself."""

    async def left(self) -> float:
        """The seconds until it is over; 0 once it is."""
        ...

    async def end(self) -> Heard:
        """What there is of it; one that still runs ends now."""
        ...

    async def drop(self) -> None:
        """End it without giving anything."""
        ...


@runtime_checkable
class HearingScreen(Protocol):
    """A ``Screen`` of a desk whose own sound can be recorded, and heard live."""

    async def listen(self, seconds: float) -> Recording:
        """Begin to record what plays there; returns once it records."""
        ...

    async def hear(self) -> Hearing:
        """What plays there now, beside everything else that is asked of the screen."""
        ...


def heard(sound: bytes) -> Heard:
    """``sound``, 16 bit stereo at 48 kHz, as a file."""
    sound = sound[: len(sound) // FRAME_BYTES * FRAME_BYTES]
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(CHANNELS)
        file.setsampwidth(SAMPLE_BYTES)
        file.setframerate(RATE)
        file.writeframes(sound)
    return Heard(out.getvalue(), len(sound) / FRAME_BYTES / RATE)


class HandRecording:
    """One that the program beside the screen makes with its ``Takes``."""

    def __init__(self, hand: HandConnection, take: int) -> None:
        self._hand = hand
        self._take = take

    @classmethod
    async def begin(cls, hand: HandConnection, seconds: float) -> "HandRecording":
        return cls(hand, (await hand.ask("listen", seconds=seconds))["take"])

    async def left(self) -> float:
        return (await self._hand.ask("listening", take=self._take))["left"]

    async def end(self) -> Heard:
        await self._hand.ask("listening", take=self._take, cut=True)
        sound = bytearray()
        while True:
            said = await self._hand.ask("heard", take=self._take, at=len(sound))
            if not said["data"]:
                return await asyncio.to_thread(heard, bytes(sound))
            sound += base64.b64decode(said["data"])

    async def drop(self) -> None:
        await self._hand.ask("listening", take=self._take, drop=True)


class HandHearing:
    """The live sound that the program beside the screen gives with its ``Listeners``."""

    def __init__(self, hand: HandConnection) -> None:
        self._hand = hand
        self._who = str(next(_listeners))

    async def next(self) -> bytes:
        said = await self._hand.aside("hear", who=self._who)
        return base64.b64decode(said["data"])

    async def close(self) -> None:
        if self._hand.alive:
            with suppress(ScreenError):
                await self._hand.aside("hear", who=self._who, end=True)
