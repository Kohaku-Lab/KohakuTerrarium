"""Whether an Enter was pressed or is the end of a line in a paste.

A terminal with bracketed paste marks what is pasted, so there every Enter is a key.
Without the marks, a paste looks like fast typing: an Enter that has text behind it in
the same read is a line of it.
"""

import time
from collections.abc import Iterable

from prompt_toolkit.key_binding import KeyPress

# The pieces of one paste follow each other within this time (seconds).
PIECES_WITHIN = 0.1


class Pasting:
    """What is known about pastes in one input box."""

    def __init__(self) -> None:
        self._marked = False
        self._lines_open = False
        self._changed_at = 0.0

    def marked(self) -> None:
        """A paste came with its marks: this terminal has them."""
        self._marked = True

    def changed(self) -> None:
        """The text of the box changed."""
        now = time.monotonic()
        if now - self._changed_at > PIECES_WITHIN:
            self._lines_open = False
        self._changed_at = now

    def goes_on(self, behind: Iterable[KeyPress]) -> bool:
        """Whether the key now handled is part of a paste; ``behind`` are the keys read
        together with it that come after it."""
        if self._marked:
            return False
        return self._lines_open or any(len(one.key) == 1 for one in behind)

    def takes_line(self, behind: Iterable[KeyPress]) -> bool:
        """As :meth:`goes_on`, for an Enter: the lines after it belong to the paste too."""
        self._lines_open = self.goes_on(behind)
        return self._lines_open


__all__ = ["Pasting"]
