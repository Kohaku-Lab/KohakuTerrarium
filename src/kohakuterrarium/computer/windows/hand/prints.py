"""What a window looks like now, asked of Windows itself. Importing works everywhere."""

import ctypes
from ctypes import wintypes

from PIL import Image

_WITH_WHAT_THE_CARD_DREW = 2
_BITS, _HEAD_BYTES = 32, 40
_NEAREST, _EFFECTIVE = 2, 0


class _Head(ctypes.Structure):
    _fields_ = [
        *(("size", wintypes.DWORD), ("width", wintypes.LONG)),
        *(("height", wintypes.LONG), ("planes", wintypes.WORD)),
        *(("bits", wintypes.WORD), ("packing", wintypes.DWORD)),
        *(("bytes", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG)),
        *(("colours", wintypes.DWORD), ("needed", wintypes.DWORD)),
    ]


class _Sheet:
    """Pixels that Windows draws into and that can be read here."""

    def __init__(self, gdi, width: int, height: int) -> None:
        self._gdi = gdi
        self._size = width, height
        self.bytes = width * height * 4
        self.at = ctypes.c_void_p()
        self.context = gdi.CreateCompatibleDC(None)
        # a negative height is a picture that begins at its top
        head = _Head(_HEAD_BYTES, width, -height, 1, _BITS)
        self._bitmap = gdi.CreateDIBSection(
            self.context, ctypes.byref(head), 0, ctypes.byref(self.at), None, 0
        )
        if self._bitmap:
            self._before = gdi.SelectObject(self.context, self._bitmap)

    @property
    def usable(self) -> bool:
        return bool(self._bitmap)

    def image(self, box: tuple[int, int, int, int]) -> Image.Image:
        """A copy of the part ``box``: left, top, right and bottom."""
        pixels = (ctypes.c_char * self.bytes).from_address(self.at.value)
        whole = Image.frombuffer("RGB", self._size, pixels, "raw", "BGRX", 0, 1)
        return whole.crop(box)

    def free(self) -> None:
        if self._bitmap:
            self._gdi.SelectObject(self.context, self._before)
            self._gdi.DeleteObject(self._bitmap)
        self._gdi.DeleteDC(self.context)


def _is_one_colour(image: Image.Image) -> bool:
    few = image.resize((16, 16), Image.NEAREST)
    return all(
        all(low == high for low, high in some.getextrema()) for some in (few, image)
    )


class Print:
    """One window, drawn again and again; tells whether it looks different."""

    def __init__(self, window: int) -> None:
        self._window = window
        self._user = ctypes.WinDLL("user32")
        self._gdi = ctypes.WinDLL("gdi32")
        self._memory = ctypes.CDLL("msvcrt")
        self._memory.memcmp.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_size_t]
        self._user.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        self._user.IsHungAppWindow.argtypes = [wintypes.HWND]
        self._user.GetDpiForWindow.argtypes = [wintypes.HWND]
        self._user.MonitorFromWindow.restype = wintypes.HMONITOR
        self._user.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        self._monitors = ctypes.WinDLL("shcore")
        self._monitors.GetDpiForMonitor.argtypes = [
            *(wintypes.HMONITOR, ctypes.c_int),
            *[ctypes.POINTER(wintypes.UINT)] * 2,
        ]
        gdi = self._gdi
        gdi.CreateCompatibleDC.restype = wintypes.HDC
        gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi.CreateDIBSection.restype = wintypes.HBITMAP
        gdi.CreateDIBSection.argtypes = [
            *(wintypes.HDC, ctypes.c_void_p, wintypes.UINT),
            *(ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD),
        ]
        gdi.SelectObject.restype = wintypes.HGDIOBJ
        gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi.DeleteDC.argtypes = [wintypes.HDC]
        self._size = (0, 0)
        self._now: _Sheet | None = None
        self._last: _Sheet | None = None

    def take(self, frame: tuple[int, int, int, int]) -> tuple[bool, Image.Image | None]:
        """Whether it differs from last time, and then how it looks inside ``frame``.

        ``frame`` is what can be seen of the window: left, top, width and height on the
        monitor. ``(True, None)`` means that the window gives no picture. That of a
        program Windows enlarges for the monitor has the size the program knows.
        """
        if self._user.IsHungAppWindow(self._window):
            # asking a program that does not answer would wait for it
            return False, None
        box = wintypes.RECT()
        self._user.GetWindowRect(self._window, ctypes.byref(box))
        share = self._drawn_at()
        size = (
            max(1, round((box.right - box.left) * share)),
            max(1, round((box.bottom - box.top) * share)),
        )
        if size != self._size or self._now is None:
            self.free()
            self._size = size
            self._now, self._last = (_Sheet(self._gdi, *size) for _ in range(2))
            known = False
        else:
            self._now, self._last = self._last, self._now
            known = True
        now, last = self._now, self._last
        if not now.usable or not last.usable:
            return True, None
        drawn = self._user.PrintWindow(
            self._window, now.context, _WITH_WHAT_THE_CARD_DREW
        )
        if not drawn:
            return True, None
        if known and self._memory.memcmp(now.at, last.at, now.bytes) == 0:
            return False, None
        left, top = frame[0] - box.left, frame[1] - box.top
        inside = (left, top, left + frame[2], top + frame[3])
        image = now.image(tuple(round(edge * share) for edge in inside))
        if _is_one_colour(image):
            # one colour is what a window gives that Windows cannot draw
            return True, None
        return True, image

    def _drawn_at(self) -> float:
        """How large the program draws, of the size it has on the monitor."""
        across, down = wintypes.UINT(), wintypes.UINT()
        monitor = self._user.MonitorFromWindow(self._window, _NEAREST)
        self._monitors.GetDpiForMonitor(
            monitor, _EFFECTIVE, ctypes.byref(across), ctypes.byref(down)
        )
        own = self._user.GetDpiForWindow(self._window)
        return own / across.value if own and across.value else 1.0

    def free(self) -> None:
        for sheet in (self._now, self._last):
            if sheet is not None:
                sheet.free()
        self._now = self._last = None
