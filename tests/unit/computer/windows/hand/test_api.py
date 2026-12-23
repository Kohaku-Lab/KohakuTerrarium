"""The calls of Windows, asked of the real one; nothing is opened or moved."""

import ctypes
import os
import sys

import pytest

from kohakuterrarium.computer.windows.hand.api import WindowsApi

if sys.platform != "win32":
    pytest.skip("asks Windows itself", allow_module_level=True)


POPUP = 0x80000000


def test_every_question_about_a_window_has_an_answer():
    api, user = WindowsApi(), ctypes.WinDLL("user32")
    user.CreateWindowExW.restype = ctypes.c_void_p
    hidden = user.CreateWindowExW(0, "STATIC", "琥珀", POPUP, 5, 6, 70, 80, *[None] * 4)
    try:
        assert api.title(hidden) == "琥珀"
        assert api.frame(hidden) == (5, 6, 70, 80)
        assert api.process_of(hidden) == os.getpid()
        assert api.owner(hidden) == 0
        assert api.is_enabled(hidden) and not api.is_minimised(hidden)
        assert hidden not in list(api.windows())
    finally:
        user.DestroyWindow(ctypes.c_void_p(hidden))


def test_the_desktop_has_a_size_and_the_user_a_last_input():
    api = WindowsApi()
    _, _, width, height = api.work_area()
    assert width > 0 and height > 0
    assert api.idle_ms() >= 0
    assert api.front() >= 0
