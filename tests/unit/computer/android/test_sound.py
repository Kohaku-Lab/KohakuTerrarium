"""What a phone plays, as its server sends it: pieces with their time."""

import asyncio
import io
import struct
import wave

import pytest

from kohakuterrarium.computer.android.hand import sound as module
from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.places.protocol import Desk

TENTH = b"\1\0\2\0" * 4800


def _sent(*pieces: tuple[float, bytes]) -> bytes:
    heads = [struct.pack(">QI", round(at * 1_000_000), len(p)) + p for at, p in pieces]
    return b"\0raw" + b"".join(heads)


@pytest.fixture
async def screen(place, android):
    await place.set_up(lambda stage: None)
    screen = await place.open(Desk("s1", "alice"))
    yield screen
    await screen.close()


async def _heard(screen, seconds: float) -> bytes:
    recording = await screen.listen(seconds)
    while await recording.left():
        await asyncio.sleep(0.01)
    with wave.open(io.BytesIO((await recording.end()).wav)) as file:
        return file.readframes(file.getnframes())


async def test_gaps_and_a_silent_phone_take_their_time(screen, android, monkeypatch):
    monkeypatch.setattr(module, "QUIET_S", 0.05)
    android.phone.sound = _sent((7.0, TENTH), (7.1, TENTH), (7.5, TENTH))
    heard = await _heard(screen, 1)
    quiet = bytes(len(TENTH))
    assert heard == TENTH * 2 + quiet * 3 + TENTH + quiet * 4


async def test_a_phone_that_gives_no_sound_says_so(screen, android):
    android.phone.sound = b"\0\0\0\0"
    with pytest.raises(ScreenError):
        await screen.listen(1)


async def test_live_sound_is_the_newest_and_ends_with_the_phone(screen, android):
    old, new = b"\3\0\4\0" * 4800, TENTH
    android.phone.sound = _sent(*((n / 10, old) for n in range(5)), *_after(0.5, new))
    hearing = await screen.hear()
    # the listener was busy meanwhile
    await asyncio.sleep(0.1)
    sound = await hearing.next()
    assert len(sound) <= len(TENTH) * 5 and sound.endswith(new * 4)
    await hearing.close()


def _after(at: float, piece: bytes) -> list[tuple[float, bytes]]:
    return [(at + n / 10, piece) for n in range(4)]
