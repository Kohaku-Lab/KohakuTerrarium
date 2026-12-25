"""Notices above the input that are about one thing, of which only the newest is shown."""

from kohakutui import App

LINK = "link"
# as good as for ever, in seconds
UNTIL_REPLACED = 86400.0
EDIT = "edit"


def tell_about(
    app: App, about: str, text: str, level: str = "info", ttl: float = 3.0
) -> None:
    """Show ``text`` in the place of what was said last ``about`` the same."""
    app.notify(text, level, ttl, key=about)


__all__ = ["EDIT", "LINK", "UNTIL_REPLACED", "tell_about"]
