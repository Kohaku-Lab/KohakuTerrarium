"""The graphics cards of the computer, and which one the programs of the seat draw on."""

import ctypes
import re
import sys
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any
from uuid import UUID

if sys.platform == "win32":
    import winreg

# A program that drew for this share of the time since the last look is told of.
DRAWS = 0.03
LOOK_EVERY_S = 3.0
_FACTORY = "770aae78-f26f-4dba-a829-253c83d1b387"
_NEXT_CARD, _DESCRIBE, _RELEASE = 12, 10, 2
_SOFTWARE = 0x2
_COUNTER = r"\GPU Engine(*)\Running Time"
_NAME = re.compile(
    r"pid_(\d+)_luid_0x([0-9A-Fa-f]+)_0x([0-9A-Fa-f]+)_.*engtype_(3D|Compute|Cuda|Graphics)"
)
_MORE_DATA = 0x800007D2
_TICKS_A_SECOND = 10_000_000
_CLASS = (
    r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
)


@dataclass(frozen=True)
class Card:
    """A graphics card; ``vulkan`` is the file its Vulkan driver is known by."""

    id: str
    name: str
    memory: int
    vulkan: str = ""


class _Description(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_wchar * 128),
        *((part, wintypes.UINT) for part in ("vendor", "device", "system", "revision")),
        *((part, ctypes.c_size_t) for part in ("memory", "beside", "shared")),
        *(("low", wintypes.DWORD), ("high", wintypes.LONG), ("flags", wintypes.UINT)),
    ]


class _Raw(ctypes.Structure):
    _fields_ = [
        ("status", wintypes.DWORD),
        ("stamp", wintypes.FILETIME),
        *(("first", ctypes.c_longlong), ("second", ctypes.c_longlong)),
        ("count", wintypes.DWORD),
    ]


class _Item(ctypes.Structure):
    _fields_ = [("name", wintypes.LPWSTR), ("value", _Raw)]


def cards() -> list[Card]:
    """The graphics cards, without the one Windows only calculates."""
    made, found = ctypes.c_void_p(), []
    kind = (ctypes.c_ubyte * 16).from_buffer_copy(UUID(_FACTORY).bytes_le)
    ctypes.OleDLL("dxgi").CreateDXGIFactory1(kind, ctypes.byref(made))
    drivers = _vulkan_drivers()
    try:
        while True:
            card = ctypes.c_void_p()
            if _call(made, _NEXT_CARD, wintypes.UINT(len(found)), ctypes.byref(card)):
                break
            about = _Description()
            _call(card, _DESCRIBE, ctypes.byref(about))
            _call(card, _RELEASE)
            found.append(about)
    finally:
        _call(made, _RELEASE)
    return [
        Card(
            _id(about.high, about.low),
            *(about.name, about.memory, drivers.get(about.name, "")),
        )
        for about in found
        if not about.flags & _SOFTWARE
    ]


class Drawing:
    """For how many seconds each process has drawn on each card since it started."""

    def __init__(self) -> None:
        counters = ctypes.WinDLL("pdh")
        counters.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
        counters.PdhAddEnglishCounterW.argtypes = [
            *(ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.c_void_p)
        ]
        counters.PdhGetRawCounterArrayW.argtypes = [ctypes.c_void_p] * 4
        self._counters = counters
        self._query, self._counter = ctypes.c_void_p(), ctypes.c_void_p()
        counters.PdhOpenQueryW(None, 0, ctypes.byref(self._query))
        counters.PdhAddEnglishCounterW(
            *(self._query, _COUNTER, 0, ctypes.byref(self._counter))
        )

    def __call__(self) -> dict[tuple[int, str], float]:
        self._counters.PdhCollectQueryData(self._query)
        size, count = wintypes.DWORD(), wintypes.DWORD()
        asked = (self._counter, ctypes.byref(size), ctypes.byref(count))
        get = self._counters.PdhGetRawCounterArrayW
        if get(*asked, None) & 0xFFFFFFFF != _MORE_DATA:
            return {}
        room = ctypes.create_string_buffer(size.value)
        if get(*asked, room):
            return {}
        items = ctypes.cast(room, ctypes.POINTER(_Item))[: count.value]
        return _summed((item.name, item.value.first) for item in items)


def _summed(rows) -> dict[tuple[int, str], float]:
    total: dict[tuple[int, str], float] = defaultdict(float)
    for name, ticks in rows:
        if found := _NAME.match(name):
            process, high, low, _ = found.groups()
            card = _id(int(high, 16), int(low, 16))
            total[int(process), card] += ticks / _TICKS_A_SECOND
    return dict(total)


class Placement:
    """Notes which programs with a window draw on another card than the strongest."""

    def __init__(
        self,
        api,
        known: Callable[[], list[Card]] = cards,
        drawn: Callable[[], dict[tuple[int, str], float]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._api = api
        self._cards = {card.id: card for card in known()}
        self._drawn = drawn or Drawing()
        self._clock = clock
        # what was drawn before the first look says nothing about now
        self._before = self._drawn()
        self._looked = clock()
        self._found: dict[int, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def misplaced(self) -> list[dict[str, Any]]:
        """Each such program once, with its card and the one it could draw on."""
        with self._lock:
            now = self._clock()
            if len(self._cards) > 1 and now - self._looked >= LOOK_EVERY_S:
                self._look(now - self._looked)
                self._looked = now
            return list(self._found.values())

    def _look(self, seconds: float) -> None:
        best = max(self._cards.values(), key=lambda card: card.memory)
        drawn, names = self._drawn(), self._api.names()
        shown, above = self._shown(), self._api.parents()
        now: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for (process, card), total in drawn.items():
            owner = _with_window(process, shown, above)
            if owner and card in self._cards:
                since = total - self._before.get((process, card), 0.0)
                now[owner][card] += since / seconds
        for process, shares in now.items():
            card = self._cards[max(shares, key=shares.get)]
            if shares[card.id] < DRAWS:
                continue
            self._found.pop(process, None)
            if card.memory < best.memory:
                program = names.get(process, "")
                self._found[process] = {
                    **{"program": program, "card": card.name, "better": best.name},
                    **{"better_id": best.id, "vulkan": best.vulkan},
                }
        self._found = {k: v for k, v in self._found.items() if k in shown}
        self._before = drawn

    def _shown(self) -> set[int]:
        windows = self._api.windows()
        return {
            self._api.process_of(window)
            for window in windows
            if self._api.title(window) and not self._api.is_furniture(window)
        }


def _with_window(process: int, shown: set[int], above: dict[int, int]) -> int:
    """The process itself, or the one above it, that has the window; or 0."""
    seen: set[int] = set()
    while process and process not in seen:
        if process in shown:
            return process
        seen.add(process)
        process = above.get(process, 0)
    return 0


def _id(high: int, low: int) -> str:
    return f"{high & 0xFFFFFFFF},{low & 0xFFFFFFFF}"


def _call(thing: ctypes.c_void_p, place: int, *values) -> int:
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.c_void_p))[0]
    address = ctypes.cast(table, ctypes.POINTER(ctypes.c_void_p))[place]
    kinds = [ctypes.c_void_p if hasattr(v, "_obj") else type(v) for v in values]
    function = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(address)
    return function(thing, *values)


def _vulkan_drivers() -> dict[str, str]:
    """The file of the Vulkan driver of each card, by the name of the card."""
    found = {}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CLASS) as cards:
        for index in range(winreg.QueryInfoKey(cards)[0]):
            try:
                with winreg.OpenKey(cards, winreg.EnumKey(cards, index)) as card:
                    name = winreg.QueryValueEx(card, "DriverDesc")[0]
                    file = winreg.QueryValueEx(card, "VulkanDriverName")[0]
            except OSError:
                continue
            found[name] = file[0] if isinstance(file, list) else file
    return found
