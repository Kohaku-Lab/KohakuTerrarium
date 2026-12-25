"""Tables whose cells are framed by drawn lines."""

from dataclasses import dataclass
from itertools import pairwise

from kohakuterrarium.utils.pdf.marks import Piece, Rules
from kohakuterrarium.utils.pdf.rows import Line, Table, cut_at, lines_of, rows_of_band

# Lines this close are one, and lines that miss each other by this much still meet.
_NEAR = 3.0
# The share of texts that may stand beside another one in the same cell.
_SHARED = 0.15


@dataclass
class Grid:
    """The frame of one table: where its lines stand, and all lines that belong to it."""

    xs: list[float]
    ys: list[float]
    rules: Rules

    def holds(self, piece: Piece) -> bool:
        middle = (piece.x0 + piece.x1) / 2
        return (
            self.xs[0] - _NEAR <= middle <= self.xs[-1] + _NEAR
            and self.ys[0] < piece.base <= self.ys[-1] + _NEAR
        )


def grids_of(rules: Rules) -> list[Grid]:
    """The frames with at least two columns that ``rules`` draw."""
    lines = [("a", *one) for one in rules.across] + [("d", *one) for one in rules.down]
    group = list(range(len(lines)))

    def root(i: int) -> int:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    across = [i for i, line in enumerate(lines) if line[0] == "a"]
    down = [i for i, line in enumerate(lines) if line[0] == "d"]
    if len(across) * len(down) > 250_000:
        return []
    for i in across:
        _, y, x0, x1 = lines[i]
        for j in down:
            _, x, y0, y1 = lines[j]
            if x0 - _NEAR <= x <= x1 + _NEAR and y0 - _NEAR <= y <= y1 + _NEAR:
                group[root(i)] = root(j)
    found: dict[int, Rules] = {}
    for i, (kind, *line) in enumerate(lines):
        one = found.setdefault(root(i), Rules())
        (one.across if kind == "a" else one.down).append(tuple(line))
    grids = []
    for one in found.values():
        xs = _places([x for x, _, _ in one.down])
        ys = _places([y for y, _, _ in one.across])
        if len(xs) >= 2 and len(ys) >= 2:
            left = min(x0 for _, x0, _ in one.across)
            right = max(x1 for _, _, x1 in one.across)
            # A frame may be open at its sides.
            xs = [left] * (left < xs[0] - _NEAR) + xs
            xs += [right] * (right > xs[-1] + _NEAR)
        if len(xs) >= 3 and len(ys) >= 2:
            grids.append(Grid(xs, ys, one))
    return grids


def _places(values: list[float]) -> list[float]:
    places: list[float] = []
    for value in sorted(values):
        if not places or value - places[-1] > _NEAR:
            places.append(value)
    return places


def table_in(grid: Grid, pieces: list[Piece]) -> Table | None:
    """The table that ``pieces`` make in their frame; None when it parts them badly."""
    columns = list(pairwise(grid.xs))
    inner = [(x, x) for x in grid.xs[1:-1]]
    bands: list[list[Piece]] = [[] for _ in pairwise(grid.ys)]
    for piece in pieces:
        at = sum(y < piece.base - piece.size / 4 for y in grid.ys[1:-1])
        bands[at] += cut_at(piece, inner)
    rows: list[list[str]] = []
    count = shared = 0
    for at, band in enumerate(bands):
        lines = []
        for line in lines_of(band):
            cells: list[Line] = [[] for _ in columns]
            for piece in line:
                cells[_column(piece, columns)].append(piece)
            count += len(line)
            shared += len(line) - sum(map(bool, cells))
            lines.append(cells)
        rows += _joined_up(grid, at, rows_of_band(lines, columns), rows)
    if len(rows) < 2 or shared > _SHARED * count:
        return None
    return Table(pieces, rows)


def _joined_up(
    grid: Grid, at: int, made: list[list[str]], rows: list[list[str]]
) -> list[list[str]]:
    """``made``, with the cells that have no line above them put into the row above."""
    if not at or not rows or len(made) != 1:
        return made
    y, row = grid.ys[at], made[0]
    left = list(row)
    for c, (x0, x1) in enumerate(pairwise(grid.xs)):
        middle = (x0 + x1) / 2
        closed = any(
            abs(line - y) <= _NEAR and a <= middle <= b
            for line, a, b in grid.rules.across
        )
        if row[c] and not closed:
            rows[-1][c] = f"{rows[-1][c]} {row[c]}".strip()
            left[c] = ""
    return [left] if any(left) else []


def _column(piece: Piece, columns: list[tuple[float, float]]) -> int:
    middle = (piece.x0 + piece.x1) / 2
    away = [max(x0 - middle, middle - x1, 0) for x0, x1 in columns]
    return away.index(min(away))


__all__ = ["Grid", "grids_of", "table_in"]
