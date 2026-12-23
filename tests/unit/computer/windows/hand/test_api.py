"""The calls of Windows, asked of the real one; nothing is opened or moved."""

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

import pytest

from kohakuterrarium.computer.windows.hand.api import WindowsApi
from kohakuterrarium.computer.windows.place import FOR_WHOM, PYTHON

if sys.platform != "win32":
    pytest.skip("asks Windows itself", allow_module_level=True)


POPUP, CHILD, COMMAND = 0x80000000, 0x40000000, 0x111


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
        assert api.main_of(hidden) == hidden and not api.is_furniture(hidden)
    finally:
        user.DestroyWindow(ctypes.c_void_p(hidden))


def test_a_dialog_hears_which_of_its_buttons_was_pressed():
    api, user = WindowsApi(), ctypes.WinDLL("user32")
    user.CreateWindowExW.restype = ctypes.c_void_p
    dialog = user.CreateWindowExW(0, "#32770", "", POPUP, 0, 0, 90, 90, *[None] * 4)
    parent = ctypes.c_void_p(dialog)
    button = user.CreateWindowExW(
        *(0, "Button", "OK", CHILD, 10, 10, 50, 20, parent, ctypes.c_void_p(7)),
        *(None, None),
    )
    try:
        # nobody can see it, so there is nothing to press at that point
        assert api.button_at(dialog, 20, 20) == 0
        assert api.press(button)
        heard = wintypes.MSG()
        assert user.PeekMessageW(ctypes.byref(heard), parent, COMMAND, COMMAND, 1)
        assert (heard.wParam, heard.lParam) == (7, button)
    finally:
        user.DestroyWindow(parent)


def test_the_desktop_has_a_size_and_the_user_a_last_input():
    api = WindowsApi()
    _, _, width, height = api.work_area()
    assert width > 0 and height > 0
    assert api.idle_ms() >= 0 and len(api.pointer()) == 2
    assert api.button_is_down() in (True, False)


def test_a_program_goes_on_when_it_is_no_longer_bound():
    code = (
        "import subprocess, sys;"
        "from kohakuterrarium.computer.windows.hand.api import WindowsApi;"
        "api = WindowsApi(); api.bind_children();"
        "wait = [sys.executable, '-c', 'import time; time.sleep(60)'];"
        "a, b = (subprocess.Popen(wait, stdout=-3, stderr=-3) for _ in range(2));"
        "assert {a.pid, b.pid} <= api.children();"
        "import os; assert api.parents()[a.pid] == os.getpid();"
        "api.end(b.pid); b.wait(5); api.unbind_children(); print(a.pid)"
    )
    env = {**os.environ, FOR_WHOM: sys.executable}
    ran = subprocess.run([PYTHON, "-c", code], capture_output=True, text=True, env=env)
    assert ran.returncode == 0, ran.stderr
    left = int(ran.stdout)
    time.sleep(0.5)
    api = WindowsApi()
    assert left in api.parents()
    api.end(left)


def test_the_front_is_a_window():
    api = WindowsApi()
    assert api.front() >= 0
