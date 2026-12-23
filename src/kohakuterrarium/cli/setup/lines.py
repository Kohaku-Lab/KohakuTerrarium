"""Folds a printed line where a reader expects it, by the columns it takes."""

from itertools import pairwise

from rich.cells import cell_len

# Signs that do not begin, or do not end, a line.
_NOT_FIRST = "、。，．：；！？）」』】》…,.:;!?)]}%"
_NOT_LAST = "（「『【《([{"


def fold(line: str, width: int) -> list[str]:
    """``line`` in rows of at most ``width`` columns, each as indented as the first.

    Rows end after a space or between two Chinese or Japanese characters. Only a
    word wider than a whole row is cut, so an address stays in one piece.
    """
    if cell_len(line) <= width:
        return [line]
    body = line.lstrip(" ")
    indent = line[: len(line) - len(body)]
    room = max(width - len(indent), 2)
    rows, row = [], ""
    for piece in _pieces(body):
        if row and cell_len(row + piece.rstrip()) > room:
            rows.append(row)
            row = ""
        while cell_len(piece.rstrip()) > room:
            head = _head(piece, room)
            rows.append(head)
            piece = piece[len(head) :]
        row += piece
    return [indent + part.rstrip() for part in (*rows, row) if part.strip()]


def _pieces(text: str) -> list[str]:
    """What stays together: words with the space after them, and single characters."""
    pieces, start = [], 0
    for at, (before, after) in enumerate(pairwise(text), start=1):
        if _parts(before, after):
            pieces.append(text[start:at])
            start = at
    return [*pieces, text[start:]]


def _parts(before: str, after: str) -> bool:
    if before == " ":
        return after != " "
    if after == " " or after in _NOT_FIRST or before in _NOT_LAST:
        return False
    return _stands_alone(before) or _stands_alone(after)


def _stands_alone(char: str) -> bool:
    """Whether a row may end beside ``char`` without a space; Korean has spaces."""
    return cell_len(char) == 2 and not "\uac00" <= char <= "\ud7a3"


def _head(word: str, room: int) -> str:
    """As much of ``word`` as fits into ``room`` columns."""
    taken = 0
    for at, char in enumerate(word):
        taken += cell_len(char)
        if taken > room:
            return word[:at]
    return word


__all__ = ["fold"]
