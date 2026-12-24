"""Finding where a text stands on the screen, for a click on it."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from kohakuterrarium.computer.pictures import opened, share_different
from kohakuterrarium.computer.places.protocol import Region, Screen, Words
from kohakuterrarium.computer.shared.signs import is_mark, pieces

READ_AGAIN_S = 0.15
# From this much a spot is no longer the one that was read.
MOVED = 0.1
SMALLEST = 8
ALIKE = 0.6
SHOWN_PLACES = 6
SHOWN_TEXT = 300
_EDGES = ".,:;…!?\"'`“”‘’«»()[]{}<>|*_-–—"


class NotPlainError(Exception):
    """The text stands in several places, or nowhere; the message says what was read."""


class NotReadError(NotPlainError):
    """The text stands nowhere."""


@dataclass(frozen=True)
class Spot:
    """One place where the text stands: its box, and the line it is part of."""

    box: Region
    line: str = ""

    @property
    def center(self) -> tuple[int, int]:
        x, y, width, height = self.box
        return x + width // 2, y + height // 2

    def __str__(self) -> str:
        x, y = self.center
        return f"({x}, {y})" + (f' in "{self.line}"' if self.line else "")


@dataclass(frozen=True)
class Found:
    """The places of a text, and the lines that hold it without saying where."""

    spots: list[Spot]
    somewhere_in: list[Words]


def places_of(text: str, lines: list[Words]) -> Found:
    """Where ``text`` stands as whole words, in reading order.

    Lines that are just these words come before words inside longer lines, which
    count only when there is no such line. Where one box holds more than the words
    asked for, their place in it is not known.
    """
    if not (wanted := _tokens(text)):
        return Found([], [])
    lines = in_reading_order(lines)
    just_these = [Spot(_box([line])) for line in lines if _tokens(line.text) == wanted]
    if just_these:
        return Found(just_these, [])
    spots, somewhere = [], []
    for line in lines:
        plain = _runs_of_parts(line, wanted)
        spots += [Spot(_box(parts), " ".join(line.text.split())) for parts in plain]
        if not plain and _runs(_tokens(line.text, whole=False), wanted):
            somewhere.append(line)
    return Found(spots, somewhere)


def in_reading_order(lines: list[Words]) -> list[Words]:
    """From top to bottom; what stands beside each other from left to right."""
    rows: list[list[Words]] = []
    for line in sorted(lines, key=lambda line: line.center[1]):
        if rows and line.center[1] - rows[-1][0].center[1] <= rows[-1][0].height / 2:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [line for row in rows for line in sorted(row, key=lambda line: line.x)]


async def find_text(
    screen: Screen,
    step: dict[str, Any],
    seconds: float,
    gate: Callable[[], None] = lambda: None,
) -> tuple[int, int]:
    """The point of the text that ``step`` clicks on, waiting ``seconds`` for it.

    Raises ``NotPlainError`` when it cannot be told which place is meant. ``gate`` is
    called before each reading and may raise to end the search.
    """
    text, region, nth = step["text"], step.get("region"), step.get("nth")
    until = time.monotonic() + seconds
    while True:
        gate()
        before = await screen.picture(pointer=False)
        lines = await screen.words(region)
        found = places_of(text, lines)
        spots = found.spots
        if len(spots) > 1 and nth is None:
            raise NotPlainError(
                f'"{text}" stands there {len(spots)} times: {_listed(spots)}; add nth, '
                "or region for the part of the screen"
            )
        if len(spots) >= (nth or 1):
            spot = spots[(nth or 1) - 1]
            if not await _moved(screen, before, spot.box):
                return spot.center
            missing = f'"{text}" was read, but the screen keeps changing there'
        else:
            missing = _missing(text, nth, found, lines)
        if time.monotonic() >= until:
            raise NotReadError(missing)
        await asyncio.sleep(READ_AGAIN_S)


def _missing(text: str, nth: int | None, found: Found, lines: list[Words]) -> str:
    if found.spots:
        there = _listed(found.spots)
        return f'"{text}" stands there only {len(found.spots)} times: {there}'
    if found.somewhere_in:
        longer = "; ".join(_shown(line) for line in found.somewhere_in[:SHOWN_PLACES])
        return (
            f'"{text}" is only part of a longer line: {longer}; name the whole line, '
            "or click with x and y"
        )
    near = _alike(text, lines)
    if near:
        said = "; ".join(_shown(line) for line in near)
        return f'"{text}" cannot be read there; alike: {said}'
    read = " ".join(line.shown for line in in_reading_order(lines))[:SHOWN_TEXT]
    read = read or "none"
    return f'"{text}" cannot be read there; text read: {read}'


def _alike(text: str, lines: list[Words]) -> list[Words]:
    """What may be the text read wrongly, the likeliest first."""
    wanted = " ".join(_tokens(text))
    scored = []
    for piece in [*lines, *(part for line in lines for part in line.parts)]:
        read = " ".join(_tokens(piece.text))
        scored.append((SequenceMatcher(None, wanted, read).ratio(), piece))
    close = sorted(
        (pair for pair in scored if pair[0] >= ALIKE), key=lambda pair: -pair[0]
    )
    near: list[Words] = []
    for _, piece in close:
        if all(piece.center != other.center for other in near):
            near.append(piece)
    return near[:SHOWN_PLACES]


async def _moved(screen: Screen, before: bytes, box: Region) -> bool:
    """Whether the spot looks different now from the picture taken before the reading."""
    full_w, full_h = screen.size
    x, y = max(0, min(box[0], full_w - SMALLEST)), max(
        0, min(box[1], full_h - SMALLEST)
    )
    width = max(SMALLEST, min(box[2], full_w - x))
    height = max(SMALLEST, min(box[3], full_h - y))
    now = await screen.picture((x, y, width, height), pointer=False)
    share = await asyncio.to_thread(_difference, before, (x, y, width, height), now)
    return share > MOVED


def _difference(before: bytes, region: Region, now: bytes) -> float:
    x, y, width, height = region
    old = opened(before).crop((x, y, x + width, y + height))
    return share_different(old, opened(now))


def _token(word: str) -> str:
    """A word as it is compared; a sign that stands alone stays as it is."""
    word = word.casefold()
    return word.strip(_EDGES) or word


def _tokens(text: str, whole: bool = True) -> list[str]:
    """The words that are compared; around a ``whole`` text its marks do not count."""
    found = pieces(text)
    if whole and not all(map(is_mark, found)):
        while is_mark(found[0]):
            found = found[1:]
        while is_mark(found[-1]):
            found = found[:-1]
    return [_token(piece) for piece in found]


def _runs_of_parts(line: Words, wanted: list[str]) -> list[list[Words]]:
    """The parts that together are just ``wanted``, for each time they stand there."""
    parts = [(part, _tokens(part.text, whole=False)) for part in line.parts]
    owners = [
        (at, n, len(own)) for at, (_, own) in enumerate(parts) for n in range(len(own))
    ]
    found = []
    for at in _runs([token for _, own in parts for token in own], wanted):
        (first, before, _), (last, n, size) = owners[at], owners[at + len(wanted) - 1]
        if before == 0 and n == size - 1:
            found.append([part for part, _ in parts[first : last + 1]])
    return found


def _runs(words: list[str], wanted: list[str]) -> list[int]:
    size = len(wanted)
    return [
        at for at in range(len(words) - size + 1) if words[at : at + size] == wanted
    ]


def _box(words: list[Words]) -> Region:
    left, top = min(w.x for w in words), min(w.y for w in words)
    right = max(w.x + w.width for w in words)
    bottom = max(w.y + w.height for w in words)
    return left, top, right - left, bottom - top


def _shown(line: Words) -> str:
    x, y = line.center
    return f'"{" ".join(line.text.split())}" at ({x}, {y})'


def _listed(spots: list[Spot]) -> str:
    listed = [f"{n}. {spot}" for n, spot in enumerate(spots[:SHOWN_PLACES], 1)]
    more = len(spots) - SHOWN_PLACES
    return "; ".join(listed) + (f"; and {more} more" if more > 0 else "")
