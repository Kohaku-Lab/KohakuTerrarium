"""The sound of several programs as one, each at its own time."""

from array import array

import pytest

from kohakuterrarium.computer.sound import mixing as module
from kohakuterrarium.computer.sound.mixing import (
    Mixed,
    ProgramEndedError,
    Timeline,
    from_floats,
)
from kohakuterrarium.computer.sound.takes import FRAME_BYTES, RATE


class Clock:
    """Time passes only while the mix waits."""

    def __init__(self) -> None:
        self.now = 100.0

    def perf_counter(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class Program:
    """Plays one value from the moment it was opened."""

    def __init__(self, clock: Clock, value: int) -> None:
        self.clock, self.value = clock, value
        self.until = clock.now
        self.closed = False

    def take(self) -> bytes:
        frames = round((self.clock.now - self.until) * RATE)
        self.until += frames / RATE
        return array("h", [self.value] * 2 * frames).tobytes()

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(module, "time", clock)
    return clock


def _seconds(mixed: Mixed, seconds: float) -> array:
    sound = array("h")
    while len(sound) < seconds * RATE * 2:
        sound.frombytes(mixed.read())
    return sound


def test_programs_come_and_go_and_none_shifts_the_others(clock):
    opened, playing = {}, {1}

    def open_program(number: int) -> Program:
        if number == 9:
            raise ProgramEndedError("gone")
        opened[number] = Program(clock, {1: 100, 2: 20, 3: 32_700}[number])
        return opened[number]

    mixed = Mixed(lambda chosen: set(playing), open_program)
    began = clock.now
    assert set(_seconds(mixed, 0.5)) == {100}
    playing |= {2, 9}
    sound = _seconds(mixed, 1)
    assert set(sound) == {100, 120} and list(sound) == sorted(sound)
    # louder than can be is as loud as can be
    playing |= {3}
    assert max(_seconds(mixed, 1)) == 32_767
    playing.clear()
    assert set(_seconds(mixed, 1)[-1000:]) == {0}
    assert all(program.closed for program in opened.values())
    # what was given is as long as what has passed
    given = mixed.read()
    assert len(given) // FRAME_BYTES < RATE and clock.now - began > 3.4


def test_a_pause_of_a_program_takes_its_time():
    now = [10.0]
    line = Timeline(lambda: now[0])
    piece = b"\1\0\1\0" * (RATE // 10)
    assert line.placed(piece, 10.0) == piece
    # half a second later, and one that is a little late follows at once
    assert line.placed(piece, 10.5) == bytes(len(piece) * 4) + piece
    assert line.placed(piece, 10.61) == piece
    now[0] = 10.75
    assert line.quiet() == b""
    now[0] = 11.05
    assert len(line.quiet()) == round(0.3 * RATE) * FRAME_BYTES


def test_samples_keep_their_loudness_and_stay_in_bounds():
    sound = array("h", from_floats(array("f", [0, 0.5, -0.5, 1, -1, 1.5]).tobytes()))
    assert list(sound) == [0, 16_384, -16_384, 32_767, -32_767, 32_767]
