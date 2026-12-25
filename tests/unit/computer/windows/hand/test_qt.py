"""What the class of a window says of a program made with Qt."""

import pytest

from kohakuterrarium.computer.windows.hand import qt


@pytest.mark.parametrize(
    ("name", "of_qt", "worked_in", "menu"),
    [
        ("Qt6102QWindowIcon", True, True, False),
        ("Qt5152QWindowOwnDCIcon", True, True, False),
        ("Qt6121QWindowPopupDropShadowSaveBits", True, False, True),
        ("Qt6102QWindowToolSaveBits", True, False, False),
        ("Qt6121QWindowToolTipDropShadowSaveBits", True, False, False),
        ("Notepad", False, False, False),
        ("QWindowIcon", False, False, False),
    ],
)
def test_the_kind_of_a_window(name, of_qt, worked_in, menu):
    assert qt.is_of_qt(name) == of_qt
    assert qt.is_worked_in(name) == worked_in
    assert qt.drops_down(name) == menu
