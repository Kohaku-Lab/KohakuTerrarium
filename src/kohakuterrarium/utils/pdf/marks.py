"""What stands on a PDF page: pieces of text and drawn lines, all with text running right."""

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

# Of the size of the letters: a gap that separates words, and one that separates pieces.
_WORD_GAP = 0.18
_PIECE_GAP = 1.0
# A drawn line is thinner than this many points.
_THIN = 3.0
# So many dots in a line are no text.
_LEADER = 5
_KEEP_SPACES = 2
_RAISED = 1

Turn = tuple[int, int]


@dataclass
class Word:
    x0: float
    x1: float
    text: str


@dataclass
class Piece:
    """Words of one line with no wide gap between them; ``base`` is where they stand."""

    block: int
    size: float
    base: float
    words: list[Word] = field(default_factory=list)

    @property
    def x0(self) -> float:
        return self.words[0].x0

    @property
    def x1(self) -> float:
        return self.words[-1].x1

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)


@dataclass
class Rules:
    """Drawn lines: ``across`` as (y, x0, x1), ``down`` as (x, y0, y1)."""

    across: list[tuple[float, float, float]] = field(default_factory=list)
    down: list[tuple[float, float, float]] = field(default_factory=list)


@dataclass
class Marks:
    """``aside`` is text that runs in another direction than most of the page."""

    pieces: list[Piece]
    aside: list[str]
    turn: Turn


def _turn_of(line: dict[str, Any]) -> Turn:
    dx, dy = line["dir"]
    return round(dx), round(dy)


def _turned(turn: Turn, x: float, y: float) -> tuple[float, float]:
    """A point where the text of direction ``turn`` runs right and its lines go down."""
    dx, dy = turn
    return dx * x + dy * y, dx * y - dy * x


def _span(turn: Turn, box: Any) -> tuple[float, float]:
    a, b = _turned(turn, box[0], box[1])[0], _turned(turn, box[2], box[3])[0]
    return min(a, b), max(a, b)


def read_marks(page: Any) -> Marks:
    """The text of a pymupdf page in pieces."""
    blocks = page.get_text("rawdict", flags=_KEEP_SPACES)["blocks"]
    lines = [
        (number, line, _turn_of(line))
        for number, block in enumerate(blocks)
        for line in block.get("lines", ())
    ]
    letters: Counter[Turn] = Counter()
    for _, line, turn in lines:
        letters[turn] += sum(len(span["chars"]) for span in line["spans"])
    most = letters.most_common(1)[0][0] if letters else (1, 0)
    if most not in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        most = (1, 0)
    pieces: list[Piece] = []
    aside: list[str] = []
    for number, line, turn in lines:
        if turn == most:
            pieces += _pieces(number, line, turn)
        else:
            said = "".join(c["c"] for span in line["spans"] for c in span["chars"])
            aside += [said.strip()] if said.strip() else []
    return Marks(pieces, aside, most)


def _pieces(number: int, line: dict[str, Any], turn: Turn) -> list[Piece]:
    made: list[Piece] = []
    piece: Piece | None = None
    end, spaced, was_raised = 0.0, False, False
    base = _base_of(line, turn)
    for span in line["spans"]:
        size = span["size"]
        raised = bool(span["flags"] & _RAISED)
        for letter in span["chars"]:
            text = letter["c"]
            if not text.strip():
                spaced = True
                continue
            x0, x1 = _span(turn, letter["bbox"])
            gap = x0 - end
            if piece is None or gap > _PIECE_GAP * max(size, piece.size):
                piece = Piece(number, size, base, [Word(x0, x1, text)])
                made.append(piece)
            elif spaced or gap > _WORD_GAP * size:
                piece.words.append(Word(x0, x1, text))
            else:
                word = piece.words[-1]
                begins = raised and not was_raised and word.text[-1].isalnum()
                word.text += f"^{text}" if begins else text
                word.x1 = max(word.x1, x1)
            piece.size = max(piece.size, size)
            end, spaced, was_raised = x1, False, raised
    return _without_leaders(made)


def _without_leaders(pieces: list[Piece]) -> list[Piece]:
    """``pieces`` of a line without the dots that lead from a title to its page."""
    dots = [w for p in pieces for w in p.words if not w.text.strip(".·…")]
    if sum(len(word.text) for word in dots) < _LEADER:
        return pieces
    gone = set(map(id, dots))
    for piece in pieces:
        piece.words = [word for word in piece.words if id(word) not in gone]
    return [piece for piece in pieces if piece.words]


def _base_of(line: dict[str, Any], turn: Turn) -> float:
    """Where the largest letters of a line stand."""
    span = max(line["spans"], key=lambda one: (one["size"], len(one["chars"])))
    return _turned(turn, *span["origin"])[1]


def read_rules(page: Any, turn: Turn) -> Rules:
    """The straight lines and thin boxes that are drawn on a pymupdf page."""
    rules = Rules()

    def add(ax: float, ay: float, bx: float, by: float) -> None:
        (x0, y0), (x1, y1) = _turned(turn, ax, ay), _turned(turn, bx, by)
        if abs(y1 - y0) <= _THIN < abs(x1 - x0):
            rules.across.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
        elif abs(x1 - x0) <= _THIN < abs(y1 - y0):
            rules.down.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))

    for path in page.get_cdrawings():
        for item in path["items"]:
            if item[0] == "l":
                add(*item[1], *item[2])
            elif item[0] == "re":
                x0, y0, x1, y1 = item[1]
                if min(x1 - x0, y1 - y0) <= _THIN:
                    add(x0, y0, x1, y1)
                elif "s" in path["type"]:
                    add(x0, y0, x1, y0)
                    add(x0, y1, x1, y1)
                    add(x0, y0, x0, y1)
                    add(x1, y0, x1, y1)
    return rules


__all__ = ["Marks", "Piece", "Rules", "Word", "read_marks", "read_rules"]
