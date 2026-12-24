"""Reads the words of a picture of a screen with two small networks (PP-OCRv6).

It also runs beside a screen, where of KohakuTerrarium there is only ``signs``.
``open_reader`` gives ``None`` where numpy, onnxruntime or the networks are missing.
"""

import hashlib
from collections import OrderedDict
from pathlib import Path
from typing import Any

from PIL import Image

from kohakuterrarium.computer.shared.signs import pieces

try:
    import numpy
    import onnxruntime
except ImportError:
    numpy = onnxruntime = None

FINDS, READS = "PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx"
THREADS = 4
# Finding: the shorter side is made at least this long, both a multiple of STEP.
SHORT_SIDE = 736
LARGEST_SCALE = 2.0
STEP = 32
INK, SURE_FOUND, SPREAD, SMALLEST = 0.3, 0.5, 1.6, 3
# Reading: a line is made this high; one answer of the network stands for COLUMN pixels.
HEIGHT, COLUMN, AT_ONCE = 48, 8, 6
SURE_READ = 0.5
# An icon often looks like one sign.
SURE_ALONE = 0.9
# From this length a line that is not read is named, such as one in Korean or Russian.
UNREAD_FROM = 3.0
# Half the width of a sign, as a share of the height of its line.
HALF_NARROW, HALF_WIDE = 0.17, 0.3
REMEMBERED = 4000

Box = tuple[int, int, int, int]
# Each sign with the middle of it, counted in pixels of the line that was read.
Signs = list[tuple[str, float]]


def open_reader(folder: Path) -> "Reader | None":
    """The reader with the networks in ``folder``, if all it needs is there and works."""
    if onnxruntime is None or not all((folder / n).is_file() for n in (FINDS, READS)):
        return None
    try:
        return Reader(folder)
    except Exception:
        return None


class Reader:
    """Finds the lines of a picture and reads them; a line seen before is remembered."""

    def __init__(self, folder: Path) -> None:
        self._finds = _network(folder / FINDS)
        self._reads = _network(folder / READS)
        listed = self._reads.get_modelmeta().custom_metadata_map["character"]
        self._signs = ["", *listed.splitlines(), " "]
        self._known: OrderedDict[bytes, tuple[Signs, float]] = OrderedDict()
        self._last: tuple[bytes, list[dict[str, Any]]] = (b"", [])

    def lines(
        self, image: Image.Image, left: int = 0, top: int = 0
    ) -> list[dict[str, Any]]:
        """Each line that can be read, with its box and the boxes of its words.

        A longer line that cannot be read is ``unread`` and has no text.
        ``left`` and ``top`` are where the picture lies on the screen. A picture that
        looks like the last one is not read again.
        """
        image = image.convert("RGB")
        mark = _mark(image) + b"%d %d" % (left, top)
        if mark != self._last[0]:
            self._last = (mark, self._read(image, left, top))
        return self._last[1]

    def _read(self, image: Image.Image, left: int, top: int) -> list[dict[str, Any]]:
        boxes = self.find(image)
        pieces = [image.crop((x, y, x + w, y + h)) for x, y, w, h in boxes]
        lines = []
        for (x, y, width, height), (signs, sure) in zip(boxes, self._recall(pieces)):
            text = "".join(sign for sign, _ in signs).strip()
            box = (left + x, top + y, width, height)
            # A line holds at least about one sign for each of its heights.
            few = len("".join(text.split())) < width / height / 2
            if width / height >= UNREAD_FROM and (few or sure < SURE_READ):
                lines.append({**_boxed("", box), "parts": [], "unread": True})
            elif text and sure >= (SURE_READ if len(text) > 1 else SURE_ALONE):
                lines.append({**_boxed(text, box), "parts": _words(signs, box)})
        return lines

    def find(self, image: Image.Image) -> list[Box]:
        """The boxes of the lines of text, read or not."""
        scale = min(LARGEST_SCALE, max(1.0, SHORT_SIDE / min(image.size)))
        size = [max(STEP, round(side * scale / STEP) * STEP) for side in image.size]
        ink = self._finds.run(None, {_input(self._finds): _wave([_fit(image, *size)])})
        wide, high = image.width / size[0], image.height / size[1]
        boxes = []
        for x1, y1, x2, y2 in _blots(ink[0][0, 0]):
            x1, x2 = max(0, round(x1 * wide)), min(image.width, round(x2 * wide))
            y1, y2 = max(0, round(y1 * high)), min(image.height, round(y2 * high))
            if x2 > x1 and y2 > y1:
                boxes.append((x1, y1, x2 - x1, y2 - y1))
        return sorted(boxes, key=lambda box: (box[1], box[0]))

    def _recall(self, pieces: list[Image.Image]) -> list[tuple[Signs, float]]:
        marks = [_mark(piece) for piece in pieces]
        new = {m: p for m, p in zip(marks, pieces) if m not in self._known}
        ordered = sorted(new, key=lambda mark: new[mark].width / new[mark].height)
        read = {mark: self._known[mark] for mark in marks if mark in self._known}
        for at in range(0, len(ordered), AT_ONCE):
            some = ordered[at : at + AT_ONCE]
            read.update(zip(some, self._spell([new[mark] for mark in some])))
        for mark in marks:
            self._known[mark] = read[mark]
            self._known.move_to_end(mark)
        while len(self._known) > REMEMBERED:
            self._known.popitem(last=False)
        return [read[mark] for mark in marks]

    def _spell(self, pieces: list[Image.Image]) -> list[tuple[Signs, float]]:
        widths = [max(1, round(HEIGHT * p.width / p.height)) for p in pieces]
        full = -(-max(widths) // COLUMN) * COLUMN
        fitted = [_fit(p, w, HEIGHT) for p, w in zip(pieces, widths)]
        out = self._reads.run(None, {_input(self._reads): _wave(fitted, full)})[0]
        return [
            self._spelled(row, full / out.shape[1] * piece.height / HEIGHT)
            for row, piece in zip(out, pieces)
        ]

    def _spelled(self, row: Any, column: float) -> tuple[Signs, float]:
        """The signs of one line; a sign that lasts for several answers counts once."""
        best, sure = row.argmax(axis=1), row.max(axis=1)
        signs, sureness, at = [], [], 0
        while at < len(best):
            end = at + 1
            while end < len(best) and best[end] == best[at]:
                end += 1
            if best[at]:
                signs.append((self._signs[best[at]], (at + end) / 2 * column))
                sureness.append(float(sure[at]))
            at = end
        return signs, sum(sureness) / len(sureness) if sureness else 0.0


def _network(path: Path) -> Any:
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = THREADS
    options.inter_op_num_threads = 1
    options.log_severity_level = 3
    options.enable_cpu_mem_arena = False
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return onnxruntime.InferenceSession(
        str(path), options, providers=["CPUExecutionProvider"]
    )


def _input(network: Any) -> str:
    return network.get_inputs()[0].name


def _fit(image: Image.Image, width: int, height: int) -> Image.Image:
    if image.size == (width, height):
        return image
    return image.resize((width, height), Image.BILINEAR)


def _mark(image: Image.Image) -> bytes:
    size = b"%d %d " % image.size
    return size + hashlib.blake2b(image.tobytes(), digest_size=16).digest()


def _wave(images: list[Image.Image], width: int = 0) -> Any:
    """Pictures of one height as the numbers -1 to 1, blue first, padded to ``width``."""
    wide, high = width or images[0].width, images[0].height
    out = numpy.zeros((len(images), 3, high, wide), numpy.float32)
    for at, image in enumerate(images):
        pixels = numpy.asarray(image, numpy.float32)[:, :, ::-1] / 127.5 - 1
        out[at, :, :, : image.width] = pixels.transpose(2, 0, 1)
    return out


def _blots(ink: Any) -> list[tuple[float, float, float, float]]:
    """The boxes around what belongs together in ``ink``, spread as text needs it."""
    solid = ink > INK
    # Two pixels that touch at a side or a corner belong together.
    edges = numpy.diff(numpy.pad(solid, ((0, 0), (1, 1))).astype(numpy.int8), axis=1)
    rows, starts = numpy.nonzero(edges == 1)
    ends = numpy.nonzero(edges == -1)[1]
    parent = list(range(len(rows)))

    def root(run: int) -> int:
        while parent[run] != run:
            parent[run] = parent[parent[run]]
            run = parent[run]
        return run

    runs = list(zip(rows.tolist(), starts.tolist(), ends.tolist()))
    above = 0
    for here, (row, start, end) in enumerate(runs):
        while runs[above][0] < row - 1 or (
            runs[above][0] == row - 1 and runs[above][2] < start
        ):
            above += 1
        at = above
        while runs[at][0] == row - 1 and runs[at][1] <= end:
            parent[root(at)] = root(here)
            at += 1
    boxes: dict[int, list[int]] = {}
    for run, (row, start, end) in enumerate(runs):
        box = boxes.setdefault(root(run), [start, row, end, row + 1])
        box[0], box[2] = min(box[0], start), max(box[2], end)
        box[3] = row + 1
    found = []
    for x1, y1, x2, y2 in boxes.values():
        wide, high = x2 - x1, y2 - y1
        if min(wide, high) < SMALLEST or ink[y1:y2, x1:x2].mean() < SURE_FOUND:
            continue
        more = wide * high * SPREAD / (2 * (wide + high))
        found.append((x1 - more, y1 - more, x2 + more, y2 + more))
    return found


def _words(signs: Signs, box: Box) -> list[dict[str, Any]]:
    """The pieces of a line; two that touch part in the middle between their signs."""
    x, y, width, height = box
    text, at = "".join(sign for sign, _ in signs), 0
    middles = [middle for sign, middle in signs for _ in sign]
    parts = []
    for piece in pieces(text):
        first = text.index(piece, at)
        at = first + len(piece)
        half = height * (HALF_NARROW if piece.isascii() else HALF_WIDE)
        if len(piece) > 1:
            half = (middles[at - 1] - middles[first]) / (len(piece) - 1) / 2
        start, end = middles[first] - half, middles[at - 1] + half
        if first and not text[first - 1].isspace():
            start = (middles[first - 1] + middles[first]) / 2
        if at < len(text) and not text[at].isspace():
            end = (middles[at - 1] + middles[at]) / 2
        start, end = max(0, round(start)), min(width, round(end))
        parts.append(_boxed(piece, (x + start, y, max(1, end - start), height)))
    return parts


def _boxed(text: str, box: Box) -> dict[str, Any]:
    x, y, width, height = box
    return {"text": text, "x": x, "y": y, "width": width, "height": height}
