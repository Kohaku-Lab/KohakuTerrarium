"""The messages of the emulator's picture stream (``emulator_controller.proto``)."""

from collections.abc import Iterator
from dataclasses import dataclass

STREAM_PATH = "/android.emulation.control.EmulatorController/streamScreenshot"
RGB = 2
COLOURS = 3
# Numbers of the fields of ImageFormat and Image.
_KIND, _WIDTH, _HEIGHT = 1, 3, 4
_FORMAT, _PIXELS = 1, 4
_NUMBER, _EIGHT_BYTES, _BYTES, _FOUR_BYTES = 0, 1, 2, 5


@dataclass(frozen=True)
class Shot:
    """One picture: rows of RGB from the top."""

    width: int
    height: int
    pixels: memoryview

    @property
    def whole(self) -> bool:
        """Whether it is a picture; a display that is off gives an empty one."""
        return 0 < len(self.pixels) == self.width * self.height * COLOURS


def wanted(fit: tuple[int, int] | None) -> bytes:
    """Ask for RGB pictures no larger than ``fit``."""
    fields = {_KIND: RGB}
    if fit is not None:
        fields |= {_WIDTH: fit[0], _HEIGHT: fit[1]}
    return b"".join(
        _number(field << 3 | _NUMBER) + _number(value)
        for field, value in fields.items()
    )


def shot(message: bytearray) -> Shot:
    width = height = 0
    pixels = memoryview(b"")
    for field, value in _fields(memoryview(message)):
        if field == _PIXELS:
            pixels = value
        elif field == _FORMAT:
            about = dict(_fields(value))
            width, height = about.get(_WIDTH, 0), about.get(_HEIGHT, 0)
    return Shot(width, height, pixels)


def _fields(raw: memoryview) -> Iterator[tuple[int, int | memoryview]]:
    at = 0
    while at < len(raw):
        key, at = _read_number(raw, at)
        match key & 0x7:
            case 0:
                value, at = _read_number(raw, at)
            case 2:
                length, at = _read_number(raw, at)
                value, at = raw[at : at + length], at + length
            case kind:
                length = 8 if kind == _EIGHT_BYTES else 4
                value, at = raw[at : at + length], at + length
        yield key >> 3, value


def _read_number(raw: memoryview, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = raw[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, at
        shift += 7


def _number(value: int) -> bytes:
    out = bytearray()
    while value >= 0x80:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)
