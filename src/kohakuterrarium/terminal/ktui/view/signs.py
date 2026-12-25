"""The marks of a creature that ktui draws in more than one place.

The hollow circle is U+25EF and the ringed one U+25CE: a font draws them. U+25CB and U+25C9
are drawn by some terminals themselves, in their thinnest line.
"""

ASKS = "?"  # waits for an answer or a decision of the user
IDLE = "◯"
STOPPED = "●"
WORKS = "⚙"

__all__ = ["ASKS", "IDLE", "STOPPED", "WORKS"]
