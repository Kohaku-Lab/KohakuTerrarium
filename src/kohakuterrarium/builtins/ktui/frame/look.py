"""Where the theme's layers are used: the frame around a page is one step from the page, what
belongs to the user one step further. Violet behind something means it has the keys.
"""

from kohakutui import App

# the head row, the columns beside a page and the key line
FRAME = "surface"
# a text field that waits
FIELD = "raised"
# the user's messages, and the current row of a list without the keys
ROLES = {"user_bg": "raised", "current_bg": "raised"}


def paint(app: App, theme: str) -> None:
    app.set_theme(theme, ROLES)
