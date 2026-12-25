"""Text that a plugin gives the model again and again."""

from collections import Counter
from typing import Any

# So many copies of one text, in one request or in as many in a row, are told.
REPEATED = 5


def texts_of(messages: list[Any]) -> Counter[str]:
    """The plain texts of ``messages``, each with how often it is there."""
    contents = [one.get("content") for one in messages if isinstance(one, dict)]
    return Counter(text for text in contents if isinstance(text, str) and text)


def copies_added(before: Counter[str], after: list[Any]) -> int:
    """How often the text stands in ``after`` that was added most often."""
    return max((texts_of(after) - before).values(), default=0)


class Repeats:
    """Counts in how many requests in a row each plugin adds the same slip."""

    def __init__(self) -> None:
        self._rows: Counter[tuple[str, str]] = Counter()

    def seen(self, slips: list[tuple[str, str]]) -> list[str]:
        """The sources whose slip was in the last ``REPEATED`` requests as well.

        ``slips`` are source and text of what the present request gets.
        """
        self._rows = Counter({one: self._rows[one] + 1 for one in set(slips)})
        return [one[0] for one, count in self._rows.items() if count == REPEATED]


__all__ = ["REPEATED", "Repeats", "copies_added", "texts_of"]
