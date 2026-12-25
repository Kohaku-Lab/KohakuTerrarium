"""Tables that only the places of their cells make."""

import re
from dataclasses import dataclass
from functools import reduce
from itertools import pairwise
from unicodedata import east_asian_width

from kohakuterrarium.utils.pdf.marks import Piece, Rules

# What begins an item of a list: a dot, a number, a letter.
_MARKER = re.compile(r"[^\w\s]|\(?\w{1,4}[.):]|\[\w+\]|\d{1,2}(\.\d+)*")
_LETTER = re.compile(r"[^\W\d_]")
# What stands in the narrow columns of a table: a number, a sign.
_VALUE = re.compile(r".*\d.*|[^\w\s]+")
# In sizes of the letters: how far two rows of a table are apart at most, how
# much larger a heading is, the narrowest between two columns, and how exactly the cells of a column stand.
_ROW_GAP = 2.6
_HEADING = 1.2
_CELL_GAP = 0.45
_WIDER = 1.25
_TEXT_GAP = 1.6
_ALIGNED = 0.5
# The share of the rows that may cross the gap between two columns, as titles do.
_CROSSING = 0.2
_FILLED = 0.3
# More columns than this are the scale of a drawing, unless most of the cells are filled.
_COLUMNS = 15
# The words, or the letters, that a line of a long cell has.
_LONG_WORDS, _LONG_LETTERS = 3, 14
# So many lines with several full columns are rows, however long the texts are.
_MANY = 5

Line = list[Piece]
Column = tuple[float, float]


@dataclass
class Table:
    pieces: list[Piece]
    rows: list[list[str]]

    @property
    def text(self) -> str:
        """The rows, with ``|`` between the cells."""
        rows = ([cell.replace("|", "\\|") for cell in row] for row in self.rows)
        return "\n".join(f"| {' | '.join(row)} |" for row in rows)


def said_in(line: Line) -> str:
    """The words of a line, or of the lines of one cell."""
    said = line[0].text if line else ""
    for before, piece in pairwise(line):
        if piece.base - before.base > 0.8 * piece.size:
            said = _joined(said, piece.text)
        else:
            gap = piece.x0 - before.x1
            said += ("" if gap < 0.15 * piece.size else " ") + piece.text
    return said


def _joined(said: str, following: str) -> str:
    """Two lines of one text; Chinese and Japanese have no space between them."""
    if not said:
        return following
    wide = all(east_asian_width(one) in "WF" for one in (said[-1], following[0]))
    return f"{said}{'' if wide else ' '}{following}"


def lines_of(pieces: list[Piece]) -> list[Line]:
    """Pieces that stand on one line, from left to right; the lines from top to bottom."""
    lines: list[Line] = []
    for piece in sorted(pieces, key=lambda one: one.base):
        last = lines[-1] if lines else None
        if last and piece.base - last[0].base <= 0.4 * min(piece.size, last[0].size):
            last.append(piece)
        else:
            lines.append([piece])
    return [sorted(line, key=lambda one: one.x0) for line in lines]


def rows_of_band(lines: list[list[Line]], columns: list[Column]) -> list[list[str]]:
    """What stands between two drawn lines: rows of their own, or one with long cells.

    ``lines`` holds the pieces of every line by their column.
    """
    lines = [line for line in lines if any(line)]
    if len(lines) < 2:
        return [[said_in(cell) for cell in line] for line in lines]
    cells = [list(filter(None, column)) for column in zip(*lines, strict=True)]
    several = [
        (cell, x1)
        for cell, (_, x1) in zip(cells, columns, strict=True)
        if len(cell) > 1
    ]
    if (
        not several
        or not _one_row([cell for cell, _ in several], len(lines))
        or not all(_goes_on(cell, right) for cell, right in several)
    ):
        return [[said_in(cell) for cell in line] for line in lines]
    return [[reduce(_joined, map(said_in, cell), "") for cell in cells]]


def _one_row(cells: list[list[Line]], count: int) -> bool:
    """Whether ``count`` lines may be one row, as their words tell."""
    full = [cell for cell in cells if len(cell) == count]
    if len(full) > 1:
        begin = [said_in(line)[:1] for cell in full for line in cell[1:]]
        if count >= _MANY or all(letter.isupper() for letter in begin):
            return False
    for cell in cells:
        said = [said_in(line) for line in cell[:-1]]
        words = sum(len(one.split()) for one in said)
        letters = sum(map(_length, said))
        if words >= _LONG_WORDS * len(said) or letters >= _LONG_LETTERS * len(said):
            return True
    return False


def _length(text: str) -> int:
    """How many letters ``text`` is as long as; a wide one counts as two."""
    return sum(1 + (east_asian_width(letter) in "WF") for letter in text)


def _goes_on(cell: list[Line], right: float) -> bool:
    """Whether each line of a cell ends because the next word had no place in it."""
    if not all(_LETTER.search(said_in(line)) for line in cell):
        return False
    for line, following in pairwise(cell):
        word = following[0].words[0]
        if line[-1].x1 + (word.x1 - word.x0) + 2 * line[-1].size < right:
            return False
    return True


def cut_at(piece: Piece, gaps: list[Column], least: float = 0.0) -> Line:
    """``piece`` in parts where one of ``gaps`` stands between two words.

    ``least`` is how wide the gap between the words is, in sizes of the letters; a
    narrow one is also wider than others of the piece.
    """
    words = [[piece.words[0]]]
    apart = [word.x0 - before.x1 for before, word in pairwise(piece.words)]
    if least and len(apart) > 1:
        least = max(least, min(_CELL_GAP, _WIDER * min(apart) / piece.size))
    for before, word in pairwise(piece.words):
        apart = word.x0 - before.x1 > least * piece.size
        if apart and any(before.x1 - 1 <= b and a <= word.x0 + 1 for a, b in gaps):
            words.append([])
        words[-1].append(word)
    return [Piece(piece.block, piece.size, piece.base, some) for some in words]


def _values(line: Line) -> Line:
    """``line`` with a piece for every value that stands close to another one."""
    everywhere = [(float("-inf"), float("inf"))]
    return [part for piece in line for part in cut_at(piece, everywhere, _CELL_GAP)]


def _are_values(line: Line) -> bool:
    said = sum(bool(_VALUE.fullmatch(piece.text)) for piece in line)
    return said > len(line) / 2


def tables_in(pieces: list[Piece], rules: Rules) -> list[Table]:
    """The tables among ``pieces``, none of which belongs to running text."""
    found = []
    for above, region in _regions(lines_of(pieces)):
        table = _table(above, region, rules)
        if table is not None:
            found.append(table)
    return found


def _regions(lines: list[Line]) -> list[tuple[Line, list[Line]]]:
    """Lines that may be a table, each with the line above them."""
    regions: list[list[Line]] = [[]]
    for line in lines:
        region = regions[-1]
        if region:
            apart = line[0].base - region[-1][0].base
            sizes = [max(p.size for p in one) for one in (line, region[-1])]
            alone = len(line) == 1 and len(region[-1]) == 1
            larger = line if sizes[0] > sizes[1] else region[-1]
            other = len(larger) < 3 and max(sizes) > _HEADING * min(sizes)
            if alone or other or apart > _ROW_GAP * max(sizes):
                regions.append(region := [])
        region.append(line)
    return [trimmed for region in regions if (trimmed := _trimmed(region))[1]]


def _trimmed(region: list[Line]) -> tuple[Line, list[Line]]:
    """The line above, and ``region`` without the lines above and below it that have no cells."""
    wide = [i for i, line in enumerate(region) if len(line) > 1]
    if len(wide) < 2:
        return [], []
    first, last = wide[0], wide[-1]
    while first and _is_row(region[first - 1]):
        first -= 1
    while last + 1 < len(region) and _is_row(region[last + 1]):
        last += 1
    return region[first - 1] if first else [], region[first : last + 1]


def _is_row(line: Line) -> bool:
    values = _values(line)
    return len(values) > 1 and _are_values(values[1:])


def _table(above: Line, region: list[Line], rules: Rules) -> Table | None:
    whole = [piece for line in region for piece in line]
    ways = [_columns(region, share) for share in (_CROSSING, 0.0)]
    columns = min(ways, key=lambda one: (_clashes(region, one), -len(one)))
    if len(columns) < 2:
        return None
    region, lines = _placed(region, columns)
    if not _is_table(lines):
        return None
    if len(columns) == 2:
        first = [said_in(line[0]) for line in lines if line[0]]
        if sum(bool(_MARKER.fullmatch(one)) for one in first) > 0.6 * len(first):
            return None
    parts = [
        part
        for column, cells in zip(columns, zip(*lines, strict=True), strict=True)
        for part in _narrow_columns(column, list(cells))
    ]
    if len(parts) > len(columns):
        columns = parts
        region, lines = _placed(region, columns)
    if above:
        (names,), (cells,) = _placed([above], columns)
        filled = sum(map(bool, cells))
        if filled == len(names) and filled > max(1, len(columns) // 2):
            whole, region, lines = above + whole, [names, *region], [cells, *lines]
    return Table(whole, _banded(region, _middled(region, lines), columns, rules))


def _middled(region: list[Line], lines: list[list[Line]]) -> list[list[Line]]:
    """``lines`` with a long cell in one row when the others stand at its middle."""
    lines = list(lines)

    def filled(at: int) -> list[int]:
        return [i for i, cell in enumerate(lines[at]) if cell]

    for at in range(1, len(lines) - 1):
        near = region[at + 1][0].base - region[at - 1][0].base
        around = filled(at - 1)
        if near > _TEXT_GAP * region[at][0].size or len(around) != 1:
            continue
        (column,), up, down = around, [], []
        if lines[at][column]:
            continue
        for i, k in zip(range(at - 1, -1, -1), range(at + 1, len(lines)), strict=False):
            if filled(i) != around or filled(k) != around:
                break
            up, down = lines[i][column] + up, down + lines[k][column]
            lines[i] = lines[k] = [[] for _ in lines[at]]
        lines[at] = [*lines[at]]
        lines[at][column] = up + down
    return lines


def _placed(
    region: list[Line], columns: list[Column]
) -> tuple[list[Line], list[list[Line]]]:
    """The lines cut between ``columns``, and their pieces by the column."""
    gaps = [(x1, x0) for (_, x1), (x0, _) in pairwise(columns)]
    least = _CELL_GAP / 2
    cut = [
        [part for piece in line for part in cut_at(piece, gaps, least)]
        for line in region
    ]
    return cut, [_by_column(line, columns) for line in cut]


def _narrow_columns(column: Column, cells: list[Line]) -> list[Column]:
    """``column`` in parts when most of its cells hold the same number of values."""
    cells = [_values(cell) for cell in cells if cell]
    rows = [cell for cell in cells if len(cell) > 1 and _are_values(cell)]
    if len(rows) < 2 or len(rows) < 0.5 * len(cells):
        return [column]
    parts = _columns(rows, _CROSSING)
    full = sum(len(row) == len(parts) and not _shared(row, parts) for row in rows)
    return parts if len(parts) > 1 and full >= 0.6 * len(rows) else [column]


def _is_table(lines: list[list[Line]]) -> bool:
    """Whether the cells fill rows and stand in columns."""
    width = len(lines[0])
    if width < 2:
        return False
    filled = [sum(map(bool, line)) for line in lines]
    if len(lines) < 3 and min(filled) < 3:
        return False
    least = _FILLED if len(lines) > 3 and width <= _COLUMNS else 2 * _FILLED
    if sum(filled) < max(least * width, min(width, 4) / 2) * len(lines):
        return False
    columns = [list(filter(None, column)) for column in zip(*lines, strict=True)]
    straight = [_straight(cells) for cells in columns if len(cells) > 1]
    return sum(straight) >= max(2, 0.6 * len(straight))


def _straight(cells: list[Line]) -> bool:
    """Whether half of the cells begin, end or have their middle at one place."""
    near = _ALIGNED * max(line[0].size for line in cells)
    for place in (
        lambda line: line[0].x0,
        lambda line: line[-1].x1,
        lambda line: (line[0].x0 + line[-1].x1) / 2,
    ):
        at = [place(line) for line in cells]
        most = max(sum(abs(one - x) <= near for one in at) for x in at)
        if most >= max(2, len(at) / 2):
            return True
    return False


def _columns(region: list[Line], share: float) -> list[Column]:
    """Where columns stand: places that more than ``share`` of the rows cover."""
    most = int(share * len(region)) if len(region) > 4 else 0
    pieces = [piece for line in region for piece in line]
    ends = sorted({x for piece in pieces for x in (piece.x0, piece.x1)})
    columns: list[Column] = []
    for x0, x1 in pairwise(ends):
        covering = sum(piece.x0 < x1 and piece.x1 > x0 for piece in pieces)
        if covering <= most:
            continue
        if columns and columns[-1][1] == x0:
            columns[-1] = (columns[-1][0], x1)
        else:
            columns.append((x0, x1))
    # A column with a few cells only.
    for piece in pieces:
        if not any(piece.x0 < x1 and piece.x1 > x0 for x0, x1 in columns):
            columns.append((piece.x0, piece.x1))
    return sorted(columns)


def _at(piece: Piece, columns: list[Column]) -> int:
    """The column that ``piece`` covers most of."""
    shared = [min(piece.x1, x1) - max(piece.x0, x0) for x0, x1 in columns]
    return shared.index(max(shared))


def _clashes(region: list[Line], columns: list[Column]) -> int:
    """How many pieces share a cell with another one."""
    return sum(_shared(line, columns) for line in region)


def _shared(line: Line, columns: list[Column]) -> int:
    return len(line) - len({_at(piece, columns) for piece in line})


def _by_column(line: Line, columns: list[Column]) -> list[Line]:
    cells: list[Line] = [[] for _ in columns]
    for piece in line:
        cells[_at(piece, columns)].append(piece)
    return cells


def _banded(
    region: list[Line], lines: list[list[Line]], columns: list[Column], rules: Rules
) -> list[list[str]]:
    """The rows, with the lines of one cell together where drawn lines part the rows."""
    left = min(line[0].x0 for line in region)
    right = max(piece.x1 for line in region for piece in line)
    top, bottom = region[0][0].base, region[-1][0].base
    places = {
        y
        for y, x0, x1 in rules.across
        if min(x1, right) - max(x0, left) > 0.8 * (right - left) and top < y < bottom
    }
    if not places:
        return [[said_in(cell) for cell in line] for line in lines if any(line)]
    bands: dict[int, list[list[Line]]] = {}
    for line, cells in zip(region, lines, strict=True):
        at = sum(y < line[0].base - line[0].size / 4 for y in places)
        bands.setdefault(at, []).append(cells)
    return [row for band in bands.values() for row in rows_of_band(band, columns)]


__all__ = [
    "Column",
    "Line",
    "Table",
    "lines_of",
    "rows_of_band",
    "said_in",
    "tables_in",
]
