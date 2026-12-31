"""What stands around the conversation, and what of it gives way in a short terminal.

It takes at most a third of the rows. Where it would take more, its parts go one by one, in
the order of ``GIVES``, until it does not; the height alone decides that.
"""

from dataclasses import dataclass

# what never goes: the row that says what happens now, and a line to write in
STAYS = 2
# the parts that give way, the first one first, and the rows that each of them takes
GIVES = {"page_tabs": 1, "frame": 2, "chat_tabs": 1, "key_line": 1}
A_THIRD = 3


@dataclass(frozen=True)
class Around:
    """The parts there is room for: the tabs of the pages, the frame of the input box, the
    row of the other conversations and the line of keys."""

    page_tabs: bool = True
    frame: bool = True
    chat_tabs: bool = True
    key_line: bool = True

    @property
    def is_short(self) -> bool:
        """Whether something had to go."""
        return not self.page_tabs


def around(rows: int, chat_tabs: bool = False) -> Around:
    """What stands around the conversation in ``rows``; ``chat_tabs``: other conversations
    have a row of their own there."""
    parts = {name: n for name, n in GIVES.items() if chat_tabs or name != "chat_tabs"}
    taken, gone = STAYS + sum(parts.values()), {}
    for name, own in parts.items():
        if taken * A_THIRD <= rows:
            break
        gone[name] = False
        taken -= own
    return Around(**gone)


__all__ = ["Around", "around"]
