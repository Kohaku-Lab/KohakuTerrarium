"""A message of the user as the conversation shows it: the middle of a long one is folded."""

from kohakutui.ui import Cell, Component, Text

from kohakuterrarium.terminal.ktui.words import many

# lines from which on a message is folded, and what stays above and below the fold
LONG = 24
HEAD, TAIL = 8, 4


def message_body(text: str) -> list[Component]:
    """The parts of the cell of a message ``text``."""
    lines = text.rstrip().split("\n")
    if len(lines) <= LONG:
        return [Text(text)]
    middle = lines[HEAD:-TAIL]
    more = many(len(middle), "… {n} more line", "… {n} more lines")
    return [
        Text("\n".join(lines[:HEAD])),
        Cell(
            title=more,
            summary="",
            icon="",
            tone="dim",
            collapsed=True,
            children=[Text("\n".join(middle))],
        ),
        Text("\n".join(lines[-TAIL:])),
    ]
