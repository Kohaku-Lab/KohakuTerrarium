"""Finds the word that somebody meant to write."""

import difflib
from collections.abc import Iterable
from typing import Any

# Close enough to be the same word with a slip in it.
_CLOSE = 0.8


def close_to(word: Any, known: Iterable[str]) -> str:
    """The known word that ``word`` was probably meant to be, or ``""``."""
    if not isinstance(word, str) or word in (known := list(known)):
        return ""
    close = difflib.get_close_matches(word, known, n=1, cutoff=_CLOSE)
    return close[0] if close else ""
