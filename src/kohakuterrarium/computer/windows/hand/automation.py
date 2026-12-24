"""UI Automation, which every program answers for a screen reader. Importing this works
on every system."""

import ctypes
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooSlow
from ctypes import wintypes
from typing import Any
from uuid import UUID

ANSWER_S = 1.5
NUMBER, STRING, YES = 3, 8, 11
KIND = 30003
_SERVER, _MANY_THREADS = 0x1, 0x0
_AUTOMATION = "ff48dba4-60ef-4201-aa87-54103eef594e"
_IUIAUTOMATION = "30cbe57d-d9d0-452a-ab13-7ac5ac4825ee"
_BELOW = 4
# Places in the tables of functions of the interfaces.
_RELEASE = 2
_FROM_WINDOW, _CONDITION = 6, 23
_FIND_ALL, _PATTERN = 6, 16
_COUNT, _ITEM = 3, 4


class Variant(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_ushort),
        ("rest", ctypes.c_ushort * 3),
        ("number", ctypes.c_longlong),
        ("more", ctypes.c_void_p),
    ]


class Element:
    """A COM object that is released together with this."""

    def __init__(self, pointer: ctypes.c_void_p) -> None:
        self.pointer = pointer

    def __bool__(self) -> bool:
        return bool(self.pointer)

    def __del__(self) -> None:
        if self.pointer:
            self._function(_RELEASE, ctypes.c_ulong)(self.pointer)

    def _function(self, place: int, result, *kinds):
        table = ctypes.cast(self.pointer, ctypes.POINTER(ctypes.c_void_p))[0]
        address = ctypes.cast(table, ctypes.POINTER(ctypes.c_void_p))[place]
        return ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *kinds)(address)

    def call(self, place: int, *values) -> None:
        """Call a function with values that have a ctypes kind; raises ``OSError``."""
        kinds = [type(value) for value in values]
        self._function(place, ctypes.HRESULT, *kinds)(self.pointer, *values)

    def get(self, place: int, *values, kind=ctypes.c_void_p):
        """Call one that writes its answer into its last argument."""
        answer = kind()
        self.call(place, *values, ctypes.pointer(answer))
        return Element(answer) if kind is ctypes.c_void_p else answer.value

    def pattern(self, number: int) -> "Element":
        """What it can do of one kind; false when it cannot."""
        return self.get(_PATTERN, ctypes.c_int(number))


class Automation:
    """The elements in the windows of programs.

    All calls run in one thread, and a program that does not answer is given up.
    """

    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(1, initializer=self._start)
        self._running: Future | None = None
        self._one_at_a_time = threading.Lock()
        self._automation = Element(ctypes.c_void_p())

    def answer(
        self, limit: float, otherwise: Any, ask: Callable[..., Any], *values: Any
    ) -> Any:
        """What ``ask`` returns; ``otherwise`` when a program keeps the thread waiting."""
        with self._one_at_a_time:
            if self._running is not None and not self._running.done():
                return otherwise
            self._running = self._worker.submit(ask, *values)
            try:
                return self._running.result(limit)
            except (OSError, TooSlow):
                return otherwise

    def _start(self) -> None:
        self._ole = ctypes.OleDLL("ole32")
        self._automatic = ctypes.WinDLL("oleaut32")
        self._ole.CoInitializeEx(None, _MANY_THREADS)
        made = ctypes.c_void_p()
        self._ole.CoCreateInstance(
            *(UUID(_AUTOMATION).bytes_le, None, _SERVER),
            *(UUID(_IUIAUTOMATION).bytes_le, ctypes.byref(made)),
        )
        self._automation = Element(made)

    def _root(self, window: int) -> Element:
        return self._automation.get(_FROM_WINDOW, wintypes.HWND(window))

    def _below(self, element: Element, about: int, wanted: Variant) -> list[Element]:
        """All elements in it whose property ``about`` has this value."""
        condition = self._automation.get(_CONDITION, ctypes.c_int(about), wanted)
        pointer = ctypes.c_void_p(condition.pointer.value)
        found = element.get(_FIND_ALL, ctypes.c_int(_BELOW), pointer)
        if not found:
            return []
        count = found.get(_COUNT, kind=ctypes.c_int)
        return [found.get(_ITEM, ctypes.c_int(index)) for index in range(count)]
