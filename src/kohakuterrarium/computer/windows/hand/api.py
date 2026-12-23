"""The calls of Windows the hand makes. Importing this works on every system."""

import ctypes
from collections.abc import Iterator
from ctypes import wintypes

SHOW_NOT_ACTIVE = 4
MINIMISE = 6
BOTTOM = 1
_KEEP_SIZE, _KEEP_PLACE, _KEEP_ACTIVE = 0x1, 0x2, 0x10
_OWNER = 4
_FRAME, _CLOAKED = 9, 14
_PROCESS_LIST, _LIMITS = 3, 9
_END_WITH_JOB = 0x2000
_WORK_AREA = 48
_AWARE_OF_EACH_MONITOR = -4
_MOST_PROCESSES = 4096
_ROOT_OWNER = 3
_EXTENDED_STYLE, _TOOL_WINDOW = -20, 0x80
_CLOSE, _COMMAND = 0x10, 0x111
_DIALOG, _BUTTON = "#32770", "Button"
_STYLE, _KIND_OF_BUTTON = -16, 0xF
# the plain and the default one; boxes, choices and frames are buttons too
_PUSH_BUTTONS = (0, 1)
_FLASH_UNTIL_SEEN = 0x2 | 0xC
_ALL_PROCESSES = 0x2
_NO_HANDLE = 2**64 - 1
_MAY_END = 0x1
# left, right and middle; only whether they are down is asked
_BUTTONS = (0x1, 0x2, 0x4)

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


class _Flash(ctypes.Structure):
    _fields_ = [
        *(("size", wintypes.UINT), ("window", wintypes.HWND)),
        *(("flags", wintypes.DWORD), ("count", wintypes.UINT)),
        ("timeout", wintypes.DWORD),
    ]


class _Process(ctypes.Structure):
    _fields_ = [
        *(("size", wintypes.DWORD), ("usage", wintypes.DWORD)),
        *(("id", wintypes.DWORD), ("heap", ctypes.c_size_t)),
        *(("module", wintypes.DWORD), ("threads", wintypes.DWORD)),
        *(("parent", wintypes.DWORD), ("priority", wintypes.LONG)),
        *(("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)),
    ]


class WindowsApi:
    """Windows and processes, in pixels of the real monitors."""

    def __init__(self) -> None:
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._composer = ctypes.WinDLL("dwmapi")
        user, kernel = self._user, self._kernel
        user.GetWindow.restype = wintypes.HWND
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetAncestor.restype = wintypes.HWND
        user.GetShellWindow.restype = wintypes.HWND
        user.GetParent.restype = wintypes.HWND
        kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        for one in (kernel.Process32FirstW, kernel.Process32NextW):
            one.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Process)]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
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
        self._limit(_END_WITH_JOB)
        if not self._kernel.AssignProcessToJobObject(
            self._job, self._kernel.GetCurrentProcess()
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def unbind_children(self) -> None:
        """Let the programs started from here go on when this process ends."""
        self._limit(0)

    def children(self) -> set[int]:
        """The processes started here, and those that they started."""
        found = _Processes()
        self._kernel.QueryInformationJobObject(
            *(self._job, _PROCESS_LIST, ctypes.byref(found), ctypes.sizeof(found)),
            None,
        )
        return set(found.ids[: found.listed]) - {self._kernel.GetCurrentProcessId()}

    def parents(self) -> dict[int, int]:
        """Every process with the one that started it."""
        found: dict[int, int] = {}
        entry = _Process(ctypes.sizeof(_Process))
        snapshot = self._kernel.CreateToolhelp32Snapshot(_ALL_PROCESSES, 0)
        if snapshot in (None, _NO_HANDLE):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            more = self._kernel.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                found[entry.id] = entry.parent
                more = self._kernel.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            self._kernel.CloseHandle(snapshot)
        return found

    def end(self, process: int) -> None:
        handle = self._kernel.OpenProcess(_MAY_END, False, process)
        if handle:
            self._kernel.TerminateProcess(handle, 1)
            self._kernel.CloseHandle(handle)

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
        self._user.InternalGetWindowText(window, text, len(text))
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

    def main_of(self, window: int) -> int:
        """The window at the start of the chain of owners; itself without one."""
        return self._user.GetAncestor(window, _ROOT_OWNER) or window

    def is_furniture(self, window: int) -> bool:
        """Whether this is the desktop itself or a palette, and no program's window."""
        style = self._user.GetWindowLongW(window, _EXTENDED_STYLE)
        shell = self._user.GetShellWindow() or 0
        return bool(style & _TOOL_WINDOW) or window == shell

    def ask_to_close(self, window: int) -> None:
        """What the X of the window does: the program may ask about unsaved work."""
        self._user.PostMessageW(window, _CLOSE, 0, 0)

    def button_at(self, window: int, x: float, y: float) -> int:
        """The push button of a dialog of Windows at a point of the monitor, or 0."""
        if self._class_of(window) != _DIALOG:
            return 0
        found: list[int] = []
        kind = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def take(child: int, _: int) -> bool:
            if self._is_push_button(child) and self._covers(child, x, y):
                found.append(child)
            return True

        self._user.EnumChildWindows(window, kind(take), 0)
        return found[0] if found else 0

    def press(self, button: int) -> bool:
        """Tell the dialog that its button was pressed; ``False`` if it cannot be told."""
        number = self._user.GetDlgCtrlID(button) & 0xFFFF
        dialog = self._user.GetParent(button)
        return bool(self._user.PostMessageW(dialog, _COMMAND, number, button))

    def flash(self, window: int) -> None:
        """Let the button in the task bar blink until the user goes there."""
        about = _Flash(ctypes.sizeof(_Flash), window, _FLASH_UNTIL_SEEN)
        self._user.FlashWindowEx(ctypes.byref(about))

    def is_enabled(self, window: int) -> bool:
        return bool(self._user.IsWindowEnabled(window))

    def is_minimised(self, window: int) -> bool:
        return bool(self._user.IsIconic(window))

    def minimise(self, window: int) -> None:
        """Minimise a window; the one behind it gets the front."""
        self._user.ShowWindowAsync(window, MINIMISE)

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

    def last_input(self) -> int:
        """When mouse or keyboard were touched last, on the clock of Windows."""
        last = _LastInput(ctypes.sizeof(_LastInput))
        self._user.GetLastInputInfo(ctypes.byref(last))
        return last.time

    def idle_ms(self) -> int:
        """How long the user has not touched mouse or keyboard."""
        return (self._kernel.GetTickCount() - self.last_input()) & 0xFFFFFFFF

    def pointer(self) -> tuple[int, int]:
        at = wintypes.POINT()
        self._user.GetCursorPos(ctypes.byref(at))
        return at.x, at.y

    def button_is_down(self) -> bool:
        """Whether the user holds a mouse button."""
        return any(self._user.GetAsyncKeyState(key) & 0x8000 for key in _BUTTONS)

    def _class_of(self, window: int) -> str:
        name = ctypes.create_unicode_buffer(256)
        self._user.GetClassNameW(window, name, len(name))
        return name.value

    def _is_push_button(self, window: int) -> bool:
        kind = self._user.GetWindowLongW(window, _STYLE) & _KIND_OF_BUTTON
        return (
            self._class_of(window) == _BUTTON
            and kind in _PUSH_BUTTONS
            and bool(self._user.IsWindowVisible(window))
            and self.is_enabled(window)
        )

    def _covers(self, window: int, x: float, y: float) -> bool:
        box = wintypes.RECT()
        self._user.GetWindowRect(window, ctypes.byref(box))
        return box.left <= x < box.right and box.top <= y < box.bottom

    def _limit(self, flags: int) -> None:
        limits = _Limits()
        limits.basic.flags = flags
        if not self._kernel.SetInformationJobObject(
            *(self._job, _LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def _place(self, window: int, box: Box, keep: int) -> None:
        self._user.SetWindowPos(window, BOTTOM, *box, keep | _KEEP_ACTIVE)

    def _cloaked(self, window: int) -> bool:
        hidden = wintypes.DWORD()
        self._composer.DwmGetWindowAttribute(
            window, _CLOAKED, ctypes.byref(hidden), ctypes.sizeof(hidden)
        )
        return bool(hidden.value)
