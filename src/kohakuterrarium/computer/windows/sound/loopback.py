"""Records what is played: all of a desktop, or one program with those it started.

Importing this works on every system.
"""

import ctypes
import time
from collections.abc import Callable
from ctypes import wintypes
from uuid import UUID

from kohakuterrarium.computer.sound.takes import (
    CHANNELS,
    FRAME_BYTES,
    RATE,
    SAMPLE_BYTES,
    SoundError,
)
from kohakuterrarium.computer.windows.hand.automation import Element
from kohakuterrarium.computer.windows.sound.activating import client_of_program

_DEVICES = "bcde0395-e52f-467c-8e3d-c4579291692e"
_IDEVICES = "a95664d2-9614-4f35-a746-de8db63617e6"
_ICLIENT = "1cb9ad4c-dbfa-4c32-b178-c2f568a703b2"
_ICAPTURE = "c8adbd64-e71e-48a0-a4de-185c395cd317"
_SERVER, _MANY_THREADS = 0x1, 0x0
_PLAYS, _CONSOLE = 0, 0
# Places in the tables of functions of the interfaces.
_USUAL_DEVICE, _ACTIVATE = 4, 3
_INITIALIZE, _START, _STOP, _SERVICE = 3, 10, 11, 14
_GET, _RELEASE, _NEXT_SIZE = 3, 4, 5
# What is played, in the format asked for.
_SHARED, _FLAGS = 0, 0x0002_0000 | 0x8000_0000 | 0x0800_0000
_BUFFER_100NS = 5_000_000
_PCM = 1
_IS_SILENT, _NO_TIME = 0x2, 0x4
_TICKS_A_SECOND = 10_000_000
_ASK_EVERY_S = 0.01
# Windows gives nothing while nothing plays; after so long that counts as silence.
_SILENT_S = 0.1
# Two pieces that lie closer together than this follow each other.
_GAP_S = 0.02
# The bytes of samples of -1, 0 and 1, which Windows makes of silence.
_DITHER = b"\x00\x01\xff"
NOTHING_PLAYS_THERE = "this desktop has no sound output"


class _Format(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        *(("kind", wintypes.WORD), ("channels", wintypes.WORD)),
        *(("rate", wintypes.DWORD), ("bytes_a_second", wintypes.DWORD)),
        *(("frame_bytes", wintypes.WORD), ("bits", wintypes.WORD)),
        ("more", wintypes.WORD),
    ]


class Loopback:
    """The ``Source`` of what ``open_client`` names, used in one thread."""

    def __init__(self, open_client: Callable[[], Element]) -> None:
        self._ole = ctypes.OleDLL("ole32")
        self._ole.CoInitializeEx(None, _MANY_THREADS)
        self._client = open_client()
        wanted = _Format(
            *(_PCM, CHANNELS, RATE, RATE * FRAME_BYTES, FRAME_BYTES, 8 * SAMPLE_BYTES)
        )
        self._client.call(
            _INITIALIZE,
            *(ctypes.c_int(_SHARED), wintypes.DWORD(_FLAGS)),
            *(ctypes.c_longlong(_BUFFER_100NS), ctypes.c_longlong(0)),
            *(ctypes.pointer(wanted), ctypes.c_void_p()),
        )
        self._capture = self._client.get(_SERVICE, _name(_ICAPTURE))
        self._client.call(_START)
        # up to when there is sound or silence, on the clock of Windows
        self.until = _now()

    def read(self) -> bytes:
        while not (piece := self.take()):
            time.sleep(_ASK_EVERY_S)
        return piece

    def take(self) -> bytes:
        """What came since the last call; empty when there is nothing yet."""
        if self._capture.get(_NEXT_SIZE, kind=ctypes.c_uint32):
            return self._piece()
        if _now() - self.until > _SILENT_S:
            return self._silence(_now() - _SILENT_S / 2)
        return b""

    def close(self) -> None:
        self._client.call(_STOP)
        # released in this thread, before COM ends in it
        self._capture = self._client = None
        self._ole.CoUninitialize()

    def _piece(self) -> bytes:
        """What Windows has now, with the silence before it."""
        data, frames = ctypes.c_void_p(), ctypes.c_uint32()
        flags, at = wintypes.DWORD(), ctypes.c_uint64()
        self._capture.call(
            _GET,
            *(ctypes.pointer(data), ctypes.pointer(frames), ctypes.pointer(flags)),
            *(ctypes.c_void_p(), ctypes.pointer(at)),
        )
        size = frames.value * FRAME_BYTES
        is_silent = flags.value & _IS_SILENT or not data.value
        sound = b"" if is_silent else ctypes.string_at(data.value, size)
        if not sound.translate(None, _DITHER):
            sound = bytes(size)
        self._capture.call(_RELEASE, frames)
        begins = at.value / _TICKS_A_SECOND
        if flags.value & _NO_TIME or not at.value:
            begins = self.until
        before = b""
        if begins - self.until > _GAP_S:
            before = self._silence(begins)
        self.until += frames.value / RATE
        return before + sound

    def _silence(self, until: float) -> bytes:
        frames = max(0, round((until - self.until) * RATE))
        self.until += frames / RATE
        return bytes(frames * FRAME_BYTES)


def of_the_desktop() -> Loopback:
    """All that is played in the session this runs in."""
    return Loopback(_client_of_desktop)


def of_program(process: int) -> Loopback:
    """What ``process`` and all that was started below it play."""
    return Loopback(lambda: client_of_program(process, _ICLIENT))


def _client_of_desktop() -> Element:
    made = ctypes.c_void_p()
    ctypes.OleDLL("ole32").CoCreateInstance(
        *(_name(_DEVICES), None, _SERVER, _name(_IDEVICES), ctypes.byref(made))
    )
    try:
        device = Element(made).get(
            _USUAL_DEVICE, ctypes.c_int(_PLAYS), ctypes.c_int(_CONSOLE)
        )
    except OSError:
        raise SoundError(NOTHING_PLAYS_THERE) from None
    return device.get(
        _ACTIVATE, _name(_ICLIENT), wintypes.DWORD(_SERVER), ctypes.c_void_p()
    )


def _name(interface: str) -> ctypes.c_char_p:
    return ctypes.c_char_p(UUID(interface).bytes_le)


def _now() -> float:
    """The clock the pieces are stamped with."""
    return time.perf_counter()
