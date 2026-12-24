"""Where the theme's layers are used: the frame around a page is one step from the page, what
belongs to the user one step further. Violet behind something means it has the keys.
"""

import os

from kohakutui import THEMES, App

from kohakuterrarium.builtins.ktui.frame.ground import AUTO, resolved

# the themes to choose from; ``auto`` follows the background of the terminal
CHOICES = (AUTO, *THEMES)
# the head row, the columns beside a page and the key line
FRAME = "surface"
# the user's messages, and the current row of a list without the keys
ROLES = {"user_bg": "raised", "current_bg": "raised"}


def paint(app: App, theme: str) -> None:
    app.set_theme(resolved(theme), ROLES)


def colourless() -> bool:
    """``NO_COLOR`` is set: what only a colour says needs a mark."""
    return bool(os.environ.get("NO_COLOR"))
