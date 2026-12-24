"""Whether an Enter was pressed or is the end of a line in a paste.

A terminal with bracketed paste marks what is pasted, so there every Enter is a key.
Without the marks, a paste looks like fast typing: an Enter that has text behind it in
the same read, or right behind it, is a line of it.
"""

import time
from collections.abc import Iterable

from prompt_toolkit.key_binding import KeyPress, KeyPressEvent

# The pieces of one paste follow each other within this time (seconds).
PIECES_WITHIN = 0.1

# So close to text, a key may be the end of a piece whose next one is on its way (seconds).
RIGHT_BEHIND = 0.03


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
        self._lines_open = self._lines_open and self._changed_within(PIECES_WITHIN)
        self._changed_at = time.monotonic()

    def _changed_within(self, seconds: float) -> bool:
        return time.monotonic() - self._changed_at < seconds

    def read_behind(self, event: KeyPressEvent) -> Iterable[KeyPress]:
        """The keys behind the one of ``event``, with what arrives while a short wait
        may still show that it belongs to a paste."""
        behind = event.key_processor.input_queue
        close = self._changed_within(RIGHT_BEHIND)
        if close and not self._marked and not self.goes_on(behind):
            time.sleep(RIGHT_BEHIND)
            event.key_processor.feed_multiple(event.app.input.read_keys())
        return behind

    def goes_on(self, behind: Iterable[KeyPress]) -> bool:
        """Whether the key now handled is part of a paste; ``behind`` are the keys read
        together with it that come after it."""
        if self._marked:
            return False
        open_still = self._lines_open and self._changed_within(PIECES_WITHIN)
        return open_still or any(len(one.key) == 1 for one in behind)

    def takes_line(self, behind: Iterable[KeyPress]) -> bool:
        """As :meth:`goes_on`, for an Enter: the lines after it belong to the paste too."""
        self._lines_open = self.goes_on(behind)
        return self._lines_open


__all__ = ["Pasting"]
