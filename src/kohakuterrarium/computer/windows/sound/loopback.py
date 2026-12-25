"""Records what is played: all of a desktop, or one program with those it started.

Importing this works on every system.
"""

import ctypes
import queue
import threading
import time
from collections.abc import Callable
from ctypes import wintypes
from uuid import UUID

from kohakuterrarium.computer.sound.mixing import Timeline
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
_INITIALIZE, _START, _STOP, _WAKES, _SERVICE = 3, 10, 11, 13, 14
_GET, _RELEASE, _NEXT_SIZE = 3, 4, 5
# What is played, in the format asked for, and an event for each piece.
_SHARED, _FLAGS = 0, 0x0002_0000 | 0x0004_0000 | 0x8000_0000 | 0x0800_0000
_BUFFER_100NS = 5_000_000
_PCM = 1
_IS_SILENT, _NO_TIME = 0x2, 0x4
_TICKS_A_SECOND = 10_000_000
_ASK_EVERY_S = 0.01
# How long is waited for an event before it is looked anyway.
_LOOK_MS = 100
_BEFORE_ALL_OTHERS = 15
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
        self._collecting = _Collecting(open_client)
        # the pieces are stamped with the same clock
        self._line = Timeline()

    @property
    def until(self) -> float:
        """Up to when there is sound or silence."""
        return self._line.until

    def read(self) -> bytes:
        while not (piece := self.take()):
            time.sleep(_ASK_EVERY_S)
        return piece

    def take(self) -> bytes:
        """What came since the last call; empty when there is nothing yet."""
        if (piece := self._collecting.next()) is not None:
            return self._line.placed(*piece)
        return self._line.quiet()

    def close(self) -> None:
        self._collecting.end()


class _Collecting:
    """Takes each piece from Windows at once, in a thread of its own.

    Of single programs Windows keeps only the last 30 ms, however much is asked for.
    """

    def __init__(self, open_client: Callable[[], Element]) -> None:
        self._open_client = open_client
        self._came: queue.SimpleQueue[tuple[bytes, float | None]] = queue.SimpleQueue()
        self._fault: Exception | None = None
        self._runs, self._ended = threading.Event(), threading.Event()
        self._thread = threading.Thread(target=self._collect, daemon=True)
        self._thread.start()
        self._runs.wait()
        if self._fault:
            raise self._fault

    def next(self) -> tuple[bytes, float | None] | None:
        """The next piece and when it began, if that is known; ``None`` for no piece."""
        try:
            return self._came.get_nowait()
        except queue.Empty:
            if self._fault:
                raise self._fault from None
            return None

    def end(self) -> None:
        self._ended.set()
        self._thread.join()

    def _collect(self) -> None:
        ole, kernel = ctypes.OleDLL("ole32"), ctypes.WinDLL("kernel32")
        kernel.CreateEventW.restype = wintypes.HANDLE
        kernel.GetCurrentThread.restype = wintypes.HANDLE
        ole.CoInitializeEx(None, _MANY_THREADS)
        there = wintypes.HANDLE(kernel.CreateEventW(None, False, False, None))
        thread = wintypes.HANDLE(kernel.GetCurrentThread())
        kernel.SetThreadPriority(thread, _BEFORE_ALL_OTHERS)
        try:
            self._record(lambda: kernel.WaitForSingleObject(there, _LOOK_MS), there)
        except Exception as exc:
            # its frames would keep the objects of this thread
            self._fault = exc.with_traceback(None)
        finally:
            kernel.CloseHandle(there)
            ole.CoUninitialize()
            self._runs.set()

    def _record(self, wait: Callable[[], int], there: wintypes.HANDLE) -> None:
        """Its objects are gone when it returns, before COM ends in this thread."""
        client = self._open_client()
        wanted = _Format(
            *(_PCM, CHANNELS, RATE, RATE * FRAME_BYTES, FRAME_BYTES, 8 * SAMPLE_BYTES)
        )
        client.call(
            _INITIALIZE,
            *(ctypes.c_int(_SHARED), wintypes.DWORD(_FLAGS)),
            *(ctypes.c_longlong(_BUFFER_100NS), ctypes.c_longlong(0)),
            *(ctypes.pointer(wanted), ctypes.c_void_p()),
        )
        client.call(_WAKES, there)
        capture = client.get(_SERVICE, _name(_ICAPTURE))
        client.call(_START)
        self._runs.set()
        try:
            while not self._ended.is_set():
                wait()
                while capture.get(_NEXT_SIZE, kind=ctypes.c_uint32):
                    self._came.put(_piece(capture))
        finally:
            client.call(_STOP)


def _piece(capture: Element) -> tuple[bytes, float | None]:
    """What Windows has now, and when it began, if that is told."""
    data, frames = ctypes.c_void_p(), ctypes.c_uint32()
    flags, at = wintypes.DWORD(), ctypes.c_uint64()
    capture.call(
        _GET,
        *(ctypes.pointer(data), ctypes.pointer(frames), ctypes.pointer(flags)),
        *(ctypes.c_void_p(), ctypes.pointer(at)),
    )
    size = frames.value * FRAME_BYTES
    is_silent = flags.value & _IS_SILENT or not data.value
    sound = b"" if is_silent else ctypes.string_at(data.value, size)
    if not sound.translate(None, _DITHER):
        sound = bytes(size)
    capture.call(_RELEASE, frames)
    if flags.value & _NO_TIME or not at.value:
        return sound, None
    return sound, at.value / _TICKS_A_SECOND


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
