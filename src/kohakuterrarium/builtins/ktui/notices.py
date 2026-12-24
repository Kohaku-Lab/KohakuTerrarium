"""Notices above the input that are about one thing, of which only the newest is shown."""

import inspect

from kohakutui import App

LINK = "link"
# as good as for ever, in seconds
UNTIL_REPLACED = 86400.0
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
        app.notify(text, level, min(ttl, 10.0))


__all__ = ["EDIT", "KEYED", "LINK", "UNTIL_REPLACED", "tell_about"]
