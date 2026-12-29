"""A recording from the source of a desk to the file: whole, side by side, and cut short."""

import asyncio
import io
import queue
import wave
from types import SimpleNamespace

import pytest

from kohakuterrarium.computer.sound import takes as module
from kohakuterrarium.computer.sound.recording import HandRecording
from kohakuterrarium.computer.sound.takes import FRAME_BYTES, RATE, SoundError, Takes

# A tenth of a second in which every sample is another one.
TENTH = b"".join((n % 60_000).to_bytes(2, "little") for n in range(RATE // 5))


class Desk:
    """Gives every recording the same pieces, as they are put in."""

    def __init__(self) -> None:
        self.sources: list[SimpleNamespace] = []
        self.takes = Takes(self._source)

    def _source(self) -> SimpleNamespace:
        pieces = queue.Queue()
        pieces.put(TENTH)
        source = SimpleNamespace(pieces=pieces, closed=False)
        source.read = lambda: pieces.get(timeout=30)
        source.close = lambda: setattr(source, "closed", True)
        self.sources.append(source)
        return source

    async def ask(self, op: str, **values) -> dict:
        return await asyncio.to_thread(self.takes.answer, {"op": op, **values})


def _sound(heard) -> bytes:
    with wave.open(io.BytesIO(heard.wav)) as file:
        assert (file.getframerate(), file.getnchannels()) == (RATE, 2)
        return file.readframes(file.getnframes())


async def test_two_recordings_overlap_and_each_has_its_own_length(monkeypatch):
    monkeypatch.setattr(module, "PIECE_BYTES", len(TENTH) // 3 // 4 * 4)
    desk = Desk()
    long, short = [await HandRecording.begin(desk, some) for some in (0.3, 0.15)]
    first, second = desk.sources
    second.pieces.put(TENTH)
    assert await asyncio.wait_for(_over(short), 30)
    assert await long.left() == pytest.approx(0.2)
    heard = await short.end()
    assert _sound(heard) == (TENTH * 2)[: round(0.15 * RATE) * FRAME_BYTES]
    first.pieces.put(TENTH)
    first.pieces.put(TENTH)
    assert await asyncio.wait_for(_over(long), 30)
    assert _sound(await long.end()) == TENTH * 3
    assert first.closed and second.closed


async def _over(recording: HandRecording) -> bool:
    while await recording.left():
        await asyncio.sleep(0.01)
    return True


async def test_one_that_is_cut_has_what_came_and_is_forgotten():
    desk = Desk()
    recording = await HandRecording.begin(desk, 60)
    ending = asyncio.create_task(recording.end())
    await asyncio.sleep(0.05)
    desk.sources[0].pieces.put(TENTH)
    heard = await ending
    assert _sound(heard) == TENTH * 2 and heard.seconds == pytest.approx(0.2)
    with pytest.raises(SoundError):
        await recording.left()


async def test_a_desk_without_sound_says_why_at_the_step():
    def broken():
        raise OSError("no sound server")

    desk = Desk()
    desk.takes = Takes(broken)
    with pytest.raises(SoundError, match="no sound server"):
        await HandRecording.begin(desk, 1)
