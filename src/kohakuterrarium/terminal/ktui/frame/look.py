"""Where the theme's layers are used: the frame around a page is one step from the page, what
belongs to the user one step further. Violet behind something means it has the keys.
"""

import os

from kohakutui import THEMES, App

# follows the background of the terminal
AUTO = "auto"
# the themes to choose from
CHOICES = (AUTO, *THEMES)
# the head row, the columns beside a page and the key line
FRAME = "surface"
# the user's messages, and the current row of a list without the keys
ROLES = {"user_bg": "raised", "current_bg": "raised"}
# FRAME in each theme; ``terminal`` has none, the terminal's own background stays there
FRAMES = {
    "kohaku-dark": "#211d19",
    "kohaku-light": "#f3eee7",
    "colorblind-dark": "#211d19",
    "colorblind-light": "#f3eee7",
    "solarized-dark": "#06313d",
    "solarized-light": "#f6efdb",
    "tokyo-night": "#1f2231",
}


def paint(app: App, theme: str) -> None:
    """``theme`` from now on, in all its colours where the terminal shows real pictures."""
    told = app.terminal
    app.set_theme(theme, ROLES, truecolor=True if told and told.pictures else None)


def frame_colour(app: App, theme: str) -> str | None:
    """What stands behind the frame around a page; None: the terminal's own background."""
    if colourless():
        return None
    if theme == AUTO:
        told = app.terminal
        theme = "kohaku-light" if told and told.light else "kohaku-dark"
    return FRAMES.get(theme)


def colourless() -> bool:
    """``NO_COLOR`` is set: what only a colour says needs a mark."""
    return bool(os.environ.get("NO_COLOR"))
