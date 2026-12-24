"""Menus and lists that drop down as windows without a title, which the driver does not
show."""

import ctypes
from ctypes import wintypes

from PIL import Image

_WHOLE = 0x2


class _About(ctypes.Structure):
    """A picture with 32 bits for each point and the first line on top."""

    _fields_ = [
        *(("size", wintypes.DWORD), ("width", wintypes.LONG)),
        *(("height", wintypes.LONG), ("planes", wintypes.WORD)),
        *(("bits", wintypes.WORD), ("compression", wintypes.DWORD)),
        *(("bytes", wintypes.DWORD), ("dense_x", wintypes.LONG)),
        *(("dense_y", wintypes.LONG), ("used", wintypes.DWORD)),
        *(("important", wintypes.DWORD), ("colours", wintypes.DWORD * 3)),
    ]


class Popups:
    """Draws such a window."""

    def __init__(self, api) -> None:
        self._api = api
        user = self._user = ctypes.WinDLL("user32")
        paint = self._paint = ctypes.WinDLL("gdi32")
        user.GetDC.restype = wintypes.HDC
        user.GetDC.argtypes = [wintypes.HWND]
        user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        user.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        paint.CreateCompatibleDC.restype = wintypes.HDC
        paint.CreateCompatibleDC.argtypes = [wintypes.HDC]
        paint.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        paint.CreateCompatibleBitmap.argtypes = [wintypes.HDC, *([ctypes.c_int] * 2)]
        paint.SelectObject.restype = wintypes.HGDIOBJ
        paint.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        paint.GetDIBits.argtypes = [
            *(wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT),
            *(ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT),
        ]
        paint.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        paint.DeleteDC.argtypes = [wintypes.HDC]

    def picture(self, window: int) -> Image.Image | None:
        """The window as it is, also when others cover it; ``None`` for one with a
        title, or when it draws nothing."""
        if self._api.title(window):
            return None
        _, _, width, height = self._api.frame(window)
        if width <= 0 or height <= 0:
            return None
        about = _About(width=width, height=-height, planes=1, bits=32)
        about.size = ctypes.sizeof(about)
        points = ctypes.create_string_buffer(width * height * 4)
        screen = self._user.GetDC(None)
        canvas = self._paint.CreateCompatibleDC(screen)
        sheet = self._paint.CreateCompatibleBitmap(screen, width, height)
        before = self._paint.SelectObject(canvas, sheet)
        drawn = self._user.PrintWindow(window, canvas, _WHOLE)
        self._paint.SelectObject(canvas, before)
        self._paint.GetDIBits(canvas, sheet, 0, height, points, ctypes.byref(about), 0)
        self._paint.DeleteObject(sheet)
        self._paint.DeleteDC(canvas)
        self._user.ReleaseDC(None, screen)
        if not drawn or not any(points.raw):
            return None
        return Image.frombytes("RGB", (width, height), points.raw, "raw", "BGRX")
