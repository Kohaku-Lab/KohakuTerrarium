"""The text of one PDF page, in the order in which it is read."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.utils.pdf.grid import grids_of, table_in
from kohakuterrarium.utils.pdf.marks import Piece, Rules, read_marks, read_rules
from kohakuterrarium.utils.pdf.rows import lines_of, said_in, tables_in

# So many lines of running text on each side make columns of a page.
_COLUMN_LINES = 8
# Of the width of its block, the length that most lines of running text have.
_FULL_LINE = 0.75
_PROSE_WORDS = 4


@dataclass
class _Part:
    """Something that is read in one go: a paragraph, a line or a table."""

    x0: float
    x1: float
    top: float
    text: str


def page_text(page: Any) -> str:
    """What a pymupdf page says; the cells of a table have ``|`` between them.

    Empty when the page has no text (requires blocking).
    """
    return "\n".join(page_parts(page))


def page_parts(page: Any) -> list[str]:
    """The paragraphs, lines and tables of a pymupdf page (requires blocking)."""
    marks = read_marks(page)
    pieces, parts = marks.pieces, []
    prose = _prose(pieces)
    gaps = _gaps([p for p in pieces if p.block in prose], prose)
    loose = [p for p in pieces if p.block not in prose]
    rules = Rules()
    if any(len(line) > 1 for line in lines_of(pieces)):
        rules = read_rules(page, marks.turn)
    for grid in grids_of(rules):
        inside = [p for p in pieces if grid.holds(p)]
        if (table := table_in(grid, inside)) is not None:
            parts.append(_part(table.pieces, table.text))
            taken = set(map(id, table.pieces))
            pieces = [p for p in pieces if id(p) not in taken]
            loose = [p for p in loose if id(p) not in taken]
    for side in _sides(loose, gaps, rules):
        for table in tables_in(side, rules):
            parts.append(_part(table.pieces, table.text))
            taken = set(map(id, table.pieces))
            side = [p for p in side if id(p) not in taken]
        parts += [_part(line, said_in(line)) for line in lines_of(side)]
    blocks: dict[int, list[Piece]] = {}
    for piece in pieces:
        if piece.block in prose:
            blocks.setdefault(piece.block, []).append(piece)
    for block in blocks.values():
        text = "\n".join(said_in(line) for line in lines_of(block))
        parts.append(_part(block, text))
    return [part.text for part in _in_order(parts, gaps)] + marks.aside


def _part(pieces: list[Piece], text: str) -> _Part:
    return _Part(
        min(p.x0 for p in pieces),
        max(p.x1 for p in pieces),
        min(p.base - p.size for p in pieces),
        text,
    )


def _prose(pieces: list[Piece]) -> set[int]:
    """The blocks of running text."""
    blocks: dict[int, list[Piece]] = {}
    for piece in pieces:
        blocks.setdefault(piece.block, []).append(piece)
    prose = set()
    for number, block in blocks.items():
        width = max(p.x1 for p in block) - min(p.x0 for p in block)
        full = [p for p in block if p.x1 - p.x0 >= _FULL_LINE * width]
        long = [p for p in full if len(p.words) >= _PROSE_WORDS or len(p.text) >= 24]
        if len(lines_of(block)) >= 2 and len(long) >= 0.6 * len(block):
            prose.add(number)
    return _without_cells(blocks, prose)


def _without_cells(blocks: dict[int, list[Piece]], prose: set[int]) -> set[int]:
    """``prose`` without columns of a table that hold long texts."""
    beside: Counter[int] = Counter()
    for line in lines_of([p for block in blocks.values() for p in block]):
        if sum(p.block not in prose for p in line) >= 2:
            beside.update({p.block for p in line if p.block in prose})
    return {n for n in prose if beside[n] < 0.7 * len(lines_of(blocks[n]))}


def _gaps(pieces: list[Piece], prose: set[int]) -> list[float]:
    """Where a page is parted into columns of running text."""
    blocks: dict[int, list[Piece]] = {}
    for piece in pieces:
        blocks.setdefault(piece.block, []).append(piece)
    boxes = [
        (min(p.x0 for p in b), max(p.x1 for p in b), len(b)) for b in blocks.values()
    ]
    gaps: list[float] = []
    for _, end, _ in sorted(boxes, key=lambda box: box[1]):
        begins = [x0 for x0, _, _ in boxes if x0 > end]
        if not begins:
            break
        x = (end + min(begins)) / 2
        left = sum(n for _, x1, n in boxes if x1 < x and x1 > (gaps[-1] if gaps else 0))
        right = sum(n for x0, _, n in boxes if x0 > x)
        crossing = sum(n for x0, x1, n in boxes if x0 < x < x1)
        if min(left, right) >= max(_COLUMN_LINES, crossing / 2):
            gaps.append(x)
    return gaps


def _side(x0: float, x1: float, gaps: list[float]) -> int:
    """The column of the page something is in; -1 when it reaches over several."""
    if any(x0 < x - 2 and x1 > x + 2 for x in gaps):
        return -1
    return sum(x0 >= x - 2 for x in gaps)


def _sides(
    pieces: list[Piece], gaps: list[float], rules: Rules
) -> Iterable[list[Piece]]:
    """``pieces`` by the column of the page; what stands between lines drawn across
    several columns stays together."""
    over = sorted(y for y, x0, x1 in rules.across if _side(x0, x1, gaps) < 0)
    wide: list[Piece] = []
    sides: dict[int, list[Piece]] = {}
    for piece in pieces:
        if over and over[0] < piece.base <= over[-1] + 1:
            wide.append(piece)
        else:
            at = _side(piece.x0, piece.x1, gaps)
            sides.setdefault(at, []).append(piece)
    return [side for side in (wide, *sides.values()) if side]


def _in_order(parts: list[_Part], gaps: list[float]) -> list[_Part]:
    """From top to bottom, and one column of the page after the other."""
    ordered: list[_Part] = []
    waiting: dict[int, list[_Part]] = {}

    def give() -> None:
        for at in sorted(waiting):
            ordered.extend(waiting[at])
        waiting.clear()

    for part in sorted(parts, key=lambda one: (one.top, one.x0)):
        at = _side(part.x0, part.x1, gaps)
        if at < 0:
            give()
            ordered.append(part)
        else:
            waiting.setdefault(at, []).append(part)
    give()
    return ordered


__all__ = ["page_parts", "page_text"]
