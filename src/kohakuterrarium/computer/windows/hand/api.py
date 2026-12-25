"""The calls of Windows the hand makes. Importing this works on every system."""

import ctypes
from ctypes import wintypes

from kohakuterrarium.computer.windows.hand import qt
from kohakuterrarium.computer.windows.hand.programs.programs import MAY_ASK, Programs

SHOW_NOT_ACTIVE = 4
MINIMISE = 6
BOTTOM, TOP = 1, 0
_KEEP_SIZE, _KEEP_PLACE, _KEEP_ACTIVE = 0x1, 0x2, 0x10
_OWNER = 4
_FRAME = 9
_PROCESS_LIST, _LIMITS = 3, 9
_END_WITH_JOB = 0x2000
_WORK_AREA = 48
_AWARE_OF_EACH_MONITOR = -4
_MOST_PROCESSES = 4096
_ROOT_OWNER = 3
_EXTENDED_STYLE, _TOOL_WINDOW = -20, 0x80
_CLOSE, _COMMAND = 0x10, 0x111
_DIALOG, _BUTTON = "#32770", "Button"
_FRAME_OF_PACKAGED = "ApplicationFrameWindow"
_INSIDE_OF_PACKAGED = "Windows.UI.Core.CoreWindow"
_PAGE = "Chrome_RenderWidgetHostHWND"
_TICKS_A_SECOND, _FROM_1601_TO_1970_S = 10_000_000, 11_644_473_600
_STYLE, _KIND_OF_BUTTON = -16, 0xF
# the plain and the default one; boxes, choices and frames are buttons too
_PUSH_BUTTONS = (0, 1)
_FLASH_UNTIL_SEEN = 0x2 | 0xC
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


class _OfThread(ctypes.Structure):
    _fields_ = [
        *(("size", wintypes.DWORD), ("flags", wintypes.DWORD)),
        *(("active", wintypes.HWND), ("listens", wintypes.HWND)),
        *(("capture", wintypes.HWND), ("menu", wintypes.HWND)),
        *(("moved", wintypes.HWND), ("caret", wintypes.HWND)),
        ("caret_box", wintypes.RECT),
    ]


class WindowsApi(Programs):
    """Windows and processes, in pixels of the real monitors."""

    def __init__(self) -> None:
        super().__init__()
        user, kernel = self._user, self._kernel
        user.GetWindow.restype = wintypes.HWND
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetAncestor.restype = wintypes.HWND
        user.GetShellWindow.restype = wintypes.HWND
        user.GetParent.restype = wintypes.HWND
        kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        user.FindWindowExW.restype = wintypes.HWND
        user.FindWindowExW.argtypes = [
            *(wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR),
        ]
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
        kernel.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            *([ctypes.POINTER(wintypes.FILETIME)] * 4),
        ]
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

    def rebind_children(self) -> None:
        """Let what still runs of them end together with this process after all."""
        self._limit(_END_WITH_JOB)

    def children(self) -> set[int]:
        """The processes started here, and those that they started."""
        found = _Processes()
        self._kernel.QueryInformationJobObject(
            *(self._job, _PROCESS_LIST, ctypes.byref(found), ctypes.sizeof(found)),
            None,
        )
        return set(found.ids[: found.listed]) - {self._kernel.GetCurrentProcessId()}

    def started(self, process: int) -> float:
        """When a process began, in seconds since 1970; 0 when it is not told."""
        began = self._times(process)[0]
        return began - _FROM_1601_TO_1970_S if began else 0.0

    def worked(self, process: int) -> float:
        """For how many seconds the processor worked for a process."""
        return sum(self._times(process)[2:])

    def _times(self, process: int) -> list[float]:
        """Its beginning, its end, and its time in the system and in the program."""
        times = [wintypes.FILETIME() for _ in range(4)]
        if handle := self._kernel.OpenProcess(MAY_ASK, False, process):
            self._kernel.GetProcessTimes(handle, *map(ctypes.byref, times))
            self._kernel.CloseHandle(handle)
        ticks = (time.dwHighDateTime << 32 | time.dwLowDateTime for time in times)
        return [number / _TICKS_A_SECOND for number in ticks]

    def program_of(self, window: int) -> int:
        """The process of the program in a window, 0 while it is not in it yet.
        Windows keeps the frame of some packaged programs in a process of its own."""
        process = self.process_of(window)
        if self.class_of(window) != _FRAME_OF_PACKAGED:
            return process
        inner = self._user.FindWindowExW(window, None, _INSIDE_OF_PACKAGED, None)
        return self.process_of(inner) if inner else 0

    def end(self, process: int) -> None:
        handle = self._kernel.OpenProcess(_MAY_END, False, process)
        if handle:
            self._kernel.TerminateProcess(handle, 1)
            self._kernel.CloseHandle(handle)

    def title(self, window: int) -> str:
        """What its title bar says; empty for a menu."""
        if qt.drops_down(self.class_of(window)):
            return ""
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
        """The window this one is a dialog or a menu of, or 0."""
        if owner := self._user.GetWindow(window, _OWNER):
            return owner
        name = self.class_of(window)
        if qt.drops_down(name):
            # it is open as long as its program works in the window below it
            below = self.works_in(window)
            return below if below != window else 0
        return self._waits_for(window) if qt.is_worked_in(name) else 0

    def _waits_for(self, dialog: int) -> int:
        """The lowest window of the same program that takes nothing while this one is
        open; Qt does not say whose dialog it is."""
        if not self.is_enabled(dialog):
            return 0
        thread = self._user.GetWindowThreadProcessId(dialog, None)
        waiting = (
            window
            for window in reversed(list(self.windows()))
            if not self.is_enabled(window)
            and self._user.GetWindowThreadProcessId(window, None) == thread
        )
        return next(waiting, 0)

    def works_in(self, window: int) -> int:
        """The window the program of this one works in now, or 0."""
        return self._of_thread(window).active or 0

    def main_of(self, window: int) -> int:
        """The window at the start of the chain of owners; itself without one."""
        main = self._user.GetAncestor(window, _ROOT_OWNER) or window
        below = self.owner(main)
        return self._user.GetAncestor(below, _ROOT_OWNER) if below else main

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
        if self.class_of(window) != _DIALOG:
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

    def parts_at(self, window: int, x: float, y: float) -> list[int]:
        """The visible parts of a window at a point of the monitors, smallest first."""
        found: list[tuple[int, int]] = []

        def take(part: int, _: int) -> bool:
            if self._user.IsWindowVisible(part) and self._covers(part, x, y):
                box = wintypes.RECT()
                self._user.GetWindowRect(part, ctypes.byref(box))
                size = (box.right - box.left) * (box.bottom - box.top)
                found.append((size, part))
            return True

        kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self._user.EnumChildWindows(window, kind(take), 0)
        return [part for _, part in sorted(found)]

    def is_inside(self, window: int, x: float, y: float) -> bool:
        """Whether a point lies in what the program draws itself, not in its frame."""
        box, corner = wintypes.RECT(), wintypes.POINT()
        self._user.GetClientRect(window, ctypes.byref(box))
        self._user.ClientToScreen(window, ctypes.byref(corner))
        return 0 <= x - corner.x < box.right and 0 <= y - corner.y < box.bottom

    def page_box(self, window: int) -> Box | None:
        """Where in a window its page lies, if a browser underneath draws one."""
        page = self._user.FindWindowExW(window, None, _PAGE, None)
        box, (left, top, _, _) = wintypes.RECT(), self.frame(window)
        if not page or not self._user.GetWindowRect(page, ctypes.byref(box)):
            return None
        width, height = box.right - box.left, box.bottom - box.top
        return box.left - left, box.top - top, width, height

    def flash(self, window: int) -> None:
        """Let the button in the task bar blink until the user goes there."""
        about = _Flash(ctypes.sizeof(_Flash), window, _FLASH_UNTIL_SEEN)
        self._user.FlashWindowEx(ctypes.byref(about))

    def listens(self, window: int) -> int:
        """The part of a window, or itself, that gets the keys of its program; or 0."""
        part = self._of_thread(window).listens or 0
        return part if part == window or self._user.IsChild(window, part) else 0

    def is_chosen(self, window: int) -> bool:
        """Whether its program takes it for the one that is worked in."""
        return self.works_in(window) == window

    def _of_thread(self, window: int) -> _OfThread:
        about = _OfThread(ctypes.sizeof(_OfThread))
        thread = self._user.GetWindowThreadProcessId(window, None)
        self._user.GetGUIThreadInfo(thread, ctypes.byref(about))
        return about

    def let_listen(self, window: int, part: int) -> bool:
        """Give the keys of a program to a part of its window; the front stays."""
        there = part == window or self._user.IsChild(window, part)
        if not there or self._user.IsHungAppWindow(window):
            return False
        own = self._kernel.GetCurrentThreadId()
        thread = self._user.GetWindowThreadProcessId(window, None)
        # only a thread that shares its input with another may decide this for it
        self._user.AttachThreadInput(own, thread, True)
        self._user.SetFocus(part)
        self._user.AttachThreadInput(own, thread, False)
        return self.listens(window) == part

    def is_enabled(self, window: int) -> bool:
        return bool(self._user.IsWindowEnabled(window))

    def is_minimised(self, window: int) -> bool:
        return bool(self._user.IsIconic(window))

    def minimise(self, window: int) -> None:
        """Minimise a window; if it has the front, the highest one of the others gets it."""
        if self.front() == window:
            # Windows gives the front to the next one below, and to none from the bottom
            self._place(window, (0, 0, 0, 0), _KEEP_SIZE | _KEEP_PLACE, TOP)
        self._user.ShowWindowAsync(window, MINIMISE)

    def is_shown(self, window: int) -> bool:
        """Whether its program has shown it yet."""
        return bool(self._user.IsWindowVisible(window))

    def show_behind(self, window: int, above: int = 0) -> None:
        """Show a window under ``above``, or under all others, without giving it the
        keyboard."""
        if self.is_minimised(window):
            self._user.ShowWindowAsync(window, SHOW_NOT_ACTIVE)
        keep = _KEEP_SIZE | _KEEP_PLACE
        self._place(window, (0, 0, 0, 0), keep, above or BOTTOM)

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

    def put_pointer(self, at: tuple[int, int]) -> None:
        self._user.SetCursorPos(*at)

    def button_is_down(self) -> bool:
        """Whether the user holds a mouse button."""
        return any(self._user.GetAsyncKeyState(key) & 0x8000 for key in _BUTTONS)

    def class_of(self, window: int) -> str:
        """The kind of window its program calls it."""
        name = ctypes.create_unicode_buffer(256)
        self._user.GetClassNameW(window, name, len(name))
        return name.value

    def _is_push_button(self, window: int) -> bool:
        kind = self._user.GetWindowLongW(window, _STYLE) & _KIND_OF_BUTTON
        return (
            self.class_of(window) == _BUTTON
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

    def _place(self, window: int, box: Box, keep: int, above: int = BOTTOM) -> None:
        self._user.SetWindowPos(window, above, *box, keep | _KEEP_ACTIVE)
