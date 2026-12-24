"""The marks of stickers in a text: ``[sticker: words]``."""

import re
from collections.abc import Callable

from kohakuterrarium.modules.chat_app.names import change_words
from kohakuterrarium.stickers.pack import Sticker, token
from kohakuterrarium.stickers.shelf import Shelf

_MARK = re.compile(r"[ \t]*\[sticker:[ \t]*([^\[\]\n]+)\]", re.IGNORECASE)
_GAP = re.compile(r"\n{3,}")


def has_mark(text: str) -> bool:
    return _MARK.search(text) is not None


def without_marks(text: str) -> str:
    """``text`` without any mark of a sticker."""
    return take_out(text, Shelf([]), chosen=True)[0]


def take_out(
    text: str,
    shelf: Shelf,
    *,
    chosen: bool = False,
    look: str = "",
    keeps: Callable[[str], bool] = lambda mark: False,
) -> tuple[str, list[Sticker]]:
    """``text`` without the marks of stickers, and the stickers.

    With ``chosen`` the marks are of a Gems with the figure ``look``: the one that fits
    is found, and a mark without one goes too. Otherwise only the exact words of a
    sticker are a mark. What ``keeps`` says yes to stays, and so does what is in code.
    """
    stickers: list[Sticker] = []

    def mark(found: re.Match) -> str:
        words = found.group(1).strip()
        whole = token(words)
        if keeps(whole):
            return found.group(0)
        one = shelf.fitting(words, look) if chosen else shelf.named(whole)
        if one is not None:
            stickers.append(one)
        return "" if one is not None or chosen else found.group(0)

    left = change_words(text, lambda words: _MARK.sub(mark, words))
    return (text if left == text else _GAP.sub("\n\n", left).strip()), stickers


__all__ = ["has_mark", "take_out", "without_marks"]
