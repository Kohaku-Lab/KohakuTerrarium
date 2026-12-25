"""Sound is taken from Windows as it comes, however late it is asked for here."""

import ctypes
import sys
import threading
from array import array

import pytest

from kohakuterrarium.computer.windows.sound.loopback import Loopback

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="wakes by Windows")

FRAMES, PIECES = 480, 50
GET, RELEASE, NEXT_SIZE, WAKES = 3, 4, 5, 13


class Pieces:
    """What Windows has to give: the next piece once the last one was taken."""

    def __init__(self) -> None:
        self.taken = 0
        self.all_taken = threading.Event()
        self.wakes = None
        self._sound = None

    def get(self, place: int, *_values, kind=None) -> int:
        return FRAMES if place == NEXT_SIZE and self.taken < PIECES else 0

    def call(self, place: int, *values) -> None:
        if place == GET:
            data, frames, _flags, _position, at = values
            loud = array("h", [100 + self.taken] * FRAMES * 2).tobytes()
            self._sound = ctypes.create_string_buffer(loud, len(loud))
            data.contents.value = ctypes.addressof(self._sound)
            frames.contents.value, at.contents.value = FRAMES, 0
        elif place == RELEASE:
            self.taken += 1
            if self.taken == PIECES:
                self.all_taken.set()
            self.wake()

    def wake(self) -> None:
        ctypes.WinDLL("kernel32").SetEvent(self.wakes)


class Client:
    """The sound of a program, as Windows gives it."""

    def __init__(self) -> None:
        self.pieces = Pieces()

    def get(self, _place: int, *_values) -> Pieces:
        return self.pieces

    def call(self, place: int, *values) -> None:
        if place == WAKES:
            self.pieces.wakes = values[0]
            self.pieces.wake()


def test_nothing_is_lost_while_nobody_asks():
    client = Client()
    sound = Loopback(lambda: client)
    try:
        assert client.pieces.all_taken.wait(
            10
        ), "Windows would have thrown the sound away"
        heard = [set(array("h", sound.take())) for _ in range(PIECES)]
    finally:
        sound.close()
    assert heard == [{100 + number} for number in range(PIECES)]


def test_what_cannot_be_opened_is_told_to_the_one_who_asks():
    def gone():
        raise OSError("no such program")

    with pytest.raises(OSError, match="no such program"):
        Loopback(gone)
