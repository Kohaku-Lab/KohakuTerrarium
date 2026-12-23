"""The calls of Windows the hand makes. Importing this works on every system."""

import ctypes
from collections.abc import Iterator
from ctypes import wintypes

SHOW_NOT_ACTIVE = 4
BOTTOM = 1
_KEEP_SIZE, _KEEP_PLACE, _KEEP_ACTIVE = 0x1, 0x2, 0x10
_OWNER = 4
_FRAME, _CLOAKED = 9, 14
_PROCESS_LIST, _LIMITS = 3, 9
_END_WITH_JOB = 0x2000
_WORK_AREA = 48
_AWARE_OF_EACH_MONITOR = -4
_MOST_PROCESSES = 4096

Box = tuple[int, int, int, int]


class _Counters(ctypes.Structure):
    _fields_ = [(f"n{index}", ctypes.c_ulonglong) for index in range(6)]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong),
        ("job_time", ctypes.c_longlong),
        ("flags", wintypes.DWORD),
        ("least", ctypes.c_size_t),
        ("most", ctypes.c_size_t),
        ("processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
    ]


class _Limits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits),
        ("io", _Counters),
        ("memory", ctypes.c_size_t * 4),
    ]


class _Processes(ctypes.Structure):
    _fields_ = [
        ("assigned", wintypes.DWORD),
        ("listed", wintypes.DWORD),
        ("ids", ctypes.c_size_t * _MOST_PROCESSES),
    ]


class _LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]


class WindowsApi:
    """Windows and processes, in pixels of the real monitors."""

    def __init__(self) -> None:
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._composer = ctypes.WinDLL("dwmapi")
        user, kernel = self._user, self._kernel
        user.GetWindow.restype = wintypes.HWND
        user.GetForegroundWindow.restype = wintypes.HWND
        user.SetWindowPos.argtypes = [
            *(wintypes.HWND, wintypes.HWND),
            *([ctypes.c_int] * 4),
            wintypes.UINT,
        ]
        user.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE] * 2
        kernel.SetInformationJobObject.argtypes = [
            *(wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD),
        ]
        kernel.QueryInformationJobObject.argtypes = [
            *(wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD),
            ctypes.c_void_p,
        ]
        user.SetProcessDpiAwarenessContext(_AWARE_OF_EACH_MONITOR)
        self._job = None

    def bind_children(self) -> None:
        """Make every program started from here on end together with this process."""
        self._job = self._kernel.CreateJobObjectW(None, None)
        limits = _Limits()
        limits.basic.flags = _END_WITH_JOB
        size = ctypes.sizeof(limits)
        done = self._kernel.SetInformationJobObject(
            self._job, _LIMITS, ctypes.byref(limits), size
        ) and self._kernel.AssignProcessToJobObject(
            self._job, self._kernel.GetCurrentProcess()
        )
        if not done:
            raise ctypes.WinError(ctypes.get_last_error())

    def children(self) -> set[int]:
        """The processes started here, and those that they started."""
        found = _Processes()
        self._kernel.QueryInformationJobObject(
            *(self._job, _PROCESS_LIST, ctypes.byref(found), ctypes.sizeof(found)),
            None,
        )
        return set(found.ids[: found.listed]) - {self._kernel.GetCurrentProcessId()}

    def windows(self) -> Iterator[int]:
        """The visible windows of all programs, the front one first."""
        found: list[int] = []
        kind = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def take(window: int, _: int) -> bool:
            if self._user.IsWindowVisible(window) and not self._cloaked(window):
                found.append(window)
            return True

        self._user.EnumWindows(kind(take), 0)
        return iter(found)

    def process_of(self, window: int) -> int:
        number = wintypes.DWORD()
        self._user.GetWindowThreadProcessId(window, ctypes.byref(number))
        return number.value

    def title(self, window: int) -> str:
        text = ctypes.create_unicode_buffer(512)
        self._user.InternalGetWindowTextW(window, text, len(text))
        return text.value

    def frame(self, window: int) -> Box:
        """Left, top, width and height of what can be seen of the window."""
        box = wintypes.RECT()
        failed = self._composer.DwmGetWindowAttribute(
            window, _FRAME, ctypes.byref(box), ctypes.sizeof(box)
        )
        if failed:
            self._user.GetWindowRect(window, ctypes.byref(box))
        return box.left, box.top, box.right - box.left, box.bottom - box.top

    def owner(self, window: int) -> int:
        """The window this one is a dialog of, or 0."""
        return self._user.GetWindow(window, _OWNER) or 0

    def is_enabled(self, window: int) -> bool:
        return bool(self._user.IsWindowEnabled(window))

    def is_minimised(self, window: int) -> bool:
        return bool(self._user.IsIconic(window))

    def show_behind(self, window: int) -> None:
        """Show a window under all others, without giving it the keyboard."""
        if self.is_minimised(window):
            self._user.ShowWindowAsync(window, SHOW_NOT_ACTIVE)
        self._place(window, (0, 0, 0, 0), _KEEP_SIZE | _KEEP_PLACE)

    def put(self, window: int, box: Box) -> None:
        self._place(window, box, 0)

    def work_area(self) -> Box:
        """The first monitor without its task bar."""
        box = wintypes.RECT()
        self._user.SystemParametersInfoW(_WORK_AREA, 0, ctypes.byref(box), 0)
        return box.left, box.top, box.right - box.left, box.bottom - box.top

    def front(self) -> int:
        return self._user.GetForegroundWindow() or 0

    def bring_front(self, window: int) -> bool:
        return bool(self._user.SetForegroundWindow(window))

    def idle_ms(self) -> int:
        """How long the user has not touched mouse or keyboard."""
        last = _LastInput(ctypes.sizeof(_LastInput))
        self._user.GetLastInputInfo(ctypes.byref(last))
        return (self._kernel.GetTickCount() - last.time) & 0xFFFFFFFF

    def _place(self, window: int, box: Box, keep: int) -> None:
        self._user.SetWindowPos(window, BOTTOM, *box, keep | _KEEP_ACTIVE)

    def _cloaked(self, window: int) -> bool:
        hidden = wintypes.DWORD()
        self._composer.DwmGetWindowAttribute(
            window, _CLOAKED, ctypes.byref(hidden), ctypes.sizeof(hidden)
        )
        return bool(hidden.value)
