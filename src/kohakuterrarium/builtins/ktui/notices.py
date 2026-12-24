"""Notices above the input that are about one thing, of which only the newest is shown."""

import inspect

from kohakutui import App

LINK = "link"
EDIT = "edit"

# With an engine that knows no keys, a notice stands below the one before it.
KEYED = "key" in inspect.signature(App.notify).parameters


def tell_about(
    app: App, about: str, text: str, level: str = "info", ttl: float = 3.0
) -> None:
    """Show ``text`` in the place of what was said last ``about`` the same."""
    if KEYED:
        app.notify(text, level, ttl, key=about)
    else:
        app.notify(text, level, ttl)


__all__ = ["EDIT", "KEYED", "LINK", "tell_about"]
