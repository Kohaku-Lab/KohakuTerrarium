"""The programs that run, and which of them have a window. Importing this works on
every system."""

import ctypes
from collections.abc import Callable, Iterator
from ctypes import wintypes

_CLOAKED = 14
_SHADOW = "SysShadow"
_ALL_PROCESSES = 0x2
_NO_HANDLE = 2**64 - 1
MAY_ASK = 0x1000
_LONGEST_PATH = 32_768
_TICKS_A_SECOND, _FROM_1601_TO_1970_S = 10_000_000, 11_644_473_600


class _Process(ctypes.Structure):
    _fields_ = [
        *(("size", wintypes.DWORD), ("used", wintypes.DWORD)),
        *(("id", wintypes.DWORD), ("heap", ctypes.c_size_t)),
        *(("module", wintypes.DWORD), ("threads", wintypes.DWORD)),
        *(("parent", wintypes.DWORD), ("priority", wintypes.LONG)),
        *(("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)),
    ]


def without_later_ones(
    parents: dict[int, int], began: Callable[[int], float]
) -> dict[int, int]:
    """``parents`` with 0 for one that ``began`` after its child: it has the id of the
    process that started the child, which has ended."""
    when = {one: began(one) for one in parents}
    return {
        child: 0 if 0 < when[child] < when.get(parent, 0) else parent
        for child, parent in parents.items()
    }


class Programs:
    """What Windows tells about programs and their windows."""

    def __init__(self) -> None:
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._composer = ctypes.WinDLL("dwmapi")
        kernel = self._kernel
        kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        for one in (kernel.Process32FirstW, kernel.Process32NextW):
            one.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Process)]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.QueryFullProcessImageNameW.argtypes = [
            *(wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR),
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            *([ctypes.POINTER(wintypes.FILETIME)] * 4),
        ]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.GetConsoleWindow.restype = wintypes.HWND

    def parents(self) -> dict[int, int]:
        """Every process with the one that started it."""
        said = {entry.id: entry.parent for entry in self._listed()}
        return without_later_ones(said, self.started)

    def started(self, process: int) -> float:
        """When a process began, in seconds since 1970; 0 when it is not told."""
        began = self._times(process)[0]
        return began - _FROM_1601_TO_1970_S if began else 0.0

    def _times(self, process: int) -> list[float]:
        """Its beginning, its end, and its time in the system and in the program."""
        times = [wintypes.FILETIME() for _ in range(4)]
        if handle := self._kernel.OpenProcess(MAY_ASK, False, process):
            self._kernel.GetProcessTimes(handle, *map(ctypes.byref, times))
            self._kernel.CloseHandle(handle)
        ticks = (time.dwHighDateTime << 32 | time.dwLowDateTime for time in times)
        return [number / _TICKS_A_SECOND for number in ticks]

    def names(self) -> dict[int, str]:
        """Every process with the name of its program."""
        return {entry.id: entry.name for entry in self._listed()}

    def path(self, process: int) -> str:
        """The file of the program that runs as ``process``; empty when not told."""
        handle = self._kernel.OpenProcess(MAY_ASK, False, process)
        if not handle:
            return ""
        text = ctypes.create_unicode_buffer(_LONGEST_PATH)
        size = wintypes.DWORD(len(text))
        self._kernel.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size))
        self._kernel.CloseHandle(handle)
        return text.value

    def _listed(self) -> Iterator[_Process]:
        entry = _Process(ctypes.sizeof(_Process))
        snapshot = self._kernel.CreateToolhelp32Snapshot(_ALL_PROCESSES, 0)
        if snapshot in (None, _NO_HANDLE):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            more = self._kernel.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                yield entry
                more = self._kernel.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            self._kernel.CloseHandle(snapshot)

    def windows(self) -> Iterator[int]:
        """The visible windows of all programs, the front one first."""
        return (
            window
            for window in self.all_windows()
            if self._user.IsWindowVisible(window)
            and not self._cloaked(window)
            and not self._is_shadow(window)
        )

    def all_windows(self) -> list[int]:
        """The windows of all programs, also those that are not to be seen."""
        found: list[int] = []
        kind = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def take(window: int, _: int) -> bool:
            found.append(window)
            return True

        self._user.EnumWindows(kind(take), 0)
        return found

    def process_of(self, window: int) -> int:
        number = wintypes.DWORD()
        self._user.GetWindowThreadProcessId(window, ctypes.byref(number))
        return number.value

    def own_console(self) -> int:
        """The window of the console this process is at, or 0."""
        return self._kernel.GetConsoleWindow() or 0

    def _is_shadow(self, window: int) -> bool:
        """Whether it is only what Windows draws around a menu."""
        name = ctypes.create_unicode_buffer(32)
        self._user.GetClassNameW(window, name, len(name))
        return name.value == _SHADOW

    def _cloaked(self, window: int) -> bool:
        hidden = wintypes.DWORD()
        self._composer.DwmGetWindowAttribute(
            window, _CLOAKED, ctypes.byref(hidden), ctypes.sizeof(hidden)
        )
        return bool(hidden.value)
