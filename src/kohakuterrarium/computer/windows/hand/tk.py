"""What the names of window classes tell of a program made with Tk.

Tk asks where the pointer of the user is, so clicks and drags that are only told to it
are lost. One click with the pointer reaches what it draws itself.
"""

_WINDOW, _BUTTON = "TkTopLevel", "Button"


def is_of_tk(name: str) -> bool:
    return name == _WINDOW


def is_button(name: str) -> bool:
    """Whether a part is one of the buttons, check boxes and choices that Windows draws
    for Tk."""
    return name == _BUTTON
