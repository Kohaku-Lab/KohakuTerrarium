"""The smallest size of the window follows the scale of its screen, up and down."""

import importlib.util
import subprocess
import sys

import pytest


@pytest.mark.skipif(
    sys.platform != "win32" or importlib.util.find_spec("clr") is None,
    reason="Requires Windows and the optional pythonnet dependency",
)
def test_minimum_size_tracks_dpi():
    code = """
import clr
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
from System.Drawing import Rectangle, Size
from System.Windows.Forms import Button, Form, FormWindowState, Screen
from types import SimpleNamespace
from kohakuterrarium.serving.desktop.titlebar import DesktopTitleBar

form = Form()
caption = DesktopTitleBar.__new__(DesktopTitleBar)
caption.form = form
caption.frame = SimpleNamespace(dpi=96, maximized=False)
caption.buttons = [Button() for _ in range(3)]
caption._state = FormWindowState.Normal
try:
    work = Screen.PrimaryScreen.WorkingArea
    form.Bounds = Rectangle(work.Left, work.Top, work.Width//4, work.Height//4)
    logical = (min(200, work.Width//8), min(150, work.Height//8))
    caption._logical_minimum = logical
    for dpi in (96, 144, 192, 96):
        caption.frame.dpi = dpi
        caption._layout()
        expected = Size(*(round(value*dpi/96) for value in logical))
        assert form.MinimumSize == expected, (dpi, form.MinimumSize, expected)
finally:
    for button in caption.buttons:
        button.Dispose()
    form.Dispose()
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
