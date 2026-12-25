"""The words the terminal engine writes by itself, in the language of the user."""

import kohakutui

from kohakuterrarium.terminal.ktui.words import say


def tell(app: kohakutui.App) -> None:
    """Has the terminal engine write its own words in the language of the user."""
    if hasattr(app, "set_words"):
        app.set_words({sentence: say(sentence) for sentence in kohakutui.WORDS})


__all__ = ["tell"]
