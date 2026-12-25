"""What the name of a window class tells of a program made with Qt."""

import re

# Qt names the kind and the look of a window in its class; the usual ones have an icon.
_OF_QT = re.compile(r"Qt\d+QWindow(\w*)")


def is_of_qt(name: str) -> bool:
    return _OF_QT.fullmatch(name) is not None


def is_worked_in(name: str) -> bool:
    """Whether it is a main window or a dialog."""
    found = _OF_QT.fullmatch(name)
    return found is not None and found[1].endswith("Icon")


def drops_down(name: str) -> bool:
    """Whether it is a menu or a list, which has the name of the program for a title
    and tells of no window it belongs to."""
    found = _OF_QT.fullmatch(name)
    return found is not None and found[1].startswith("Popup")
