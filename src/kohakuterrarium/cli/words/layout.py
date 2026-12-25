"""Lines for a terminal, measured in columns: Chinese and Japanese take two a character."""

import re
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from unicodedata import east_asian_width

# a word, or one character of a script without spaces with the marks that cling to it
_PIECES = re.compile(
    r"[（「『《【]*[\u3000-\u9fff\uff00-\uffef][，。、；：！？）」』》】]*"
    r"|[^\s\u3000-\u9fff\uff00-\uffef]+[，。、；：！？）」』》】]*"
    r"|\s+"
)


def cells(text: str) -> int:
    """How many columns of a terminal ``text`` takes."""
    return sum(2 if east_asian_width(c) in "WF" else 1 for c in text)


def wrapped(text: str, width: int) -> list[str]:
    """``text`` in lines of at most ``width`` columns."""
    lines, line = [], ""
    for piece in _PIECES.findall(" ".join(text.split())):
        if line and cells(line + piece.rstrip()) > width:
            lines.append(line.rstrip())
            line = ""
        line += piece if line else piece.lstrip()
    return [*lines, line.rstrip()] if line.strip() else lines


def facts(rows: Iterable[tuple[str, Any]], indent: str = "  ") -> list[str]:
    """``name: value`` lines with the values below each other; an empty value is left out."""
    shown = [(name, str(value)) for name, value in rows if value]
    width = max((cells(name) for name, _ in shown), default=0)
    return [
        f"{indent}{name}: {' ' * (width - cells(name))}{value}" for name, value in shown
    ]


def table(head: Iterable[str], rows: Iterable[Iterable[Any]]) -> list[str]:
    """The lines of a table: its head, a rule, and ``rows`` with their columns aligned."""
    names = list(head)
    lines = [names, *([str(value) for value in row] for row in rows)]
    widths = [max(cells(line[at]) for line in lines) for at in range(len(names))]
    lines.insert(1, ["-" * width for width in widths])
    return [
        "  ".join(
            text + " " * (width - cells(text)) for text, width in zip(line, widths)
        ).rstrip()
        for line in lines
    ]


def moment(written: str | None) -> str:
    """A time kept as ISO text, to the minute and as the clock here shows it."""
    return (
        f"{datetime.fromisoformat(written).astimezone():%Y-%m-%d %H:%M}"
        if written
        else "-"
    )


__all__ = ["cells", "facts", "moment", "table", "wrapped"]
