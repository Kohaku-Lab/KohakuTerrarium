"""The messages the control server of scrcpy 5.1 understands, as bytes."""

import struct

DOWN, UP, MOVE = 0, 1, 2
FINGER = 0
PRESSED = 0xFFFF
NOTCHES = 16
TEXT_BYTES = 300
# The server's only answer here: a kind, and the number of the text it took.
ANSWER_BYTES = 9
TAKEN = 1

_KEY, _TEXT, _TOUCH, _SCROLL, _PASTE = 0, 1, 2, 3, 9
_LARGEST = 0x7FFF


def key(action: int, code: int, modifiers: int = 0) -> bytes:
    return struct.pack(">BBiii", _KEY, action, code, 0, modifiers)


def text(ascii_text: str) -> bytes:
    """Up to ``TEXT_BYTES`` characters that keys of a keyboard can write."""
    data = ascii_text.encode("ascii")
    return struct.pack(">BI", _TEXT, len(data)) + data


def touch(action: int, x: float, y: float, size: tuple[int, int]) -> bytes:
    force = 0 if action == UP else PRESSED
    return struct.pack(
        *(">BBqiiHHHII", _TOUCH, action, FINGER, round(x), round(y), *size),
        *(force, 0, 0),
    )


def scroll(x: float, y: float, dx: int, dy: int, size: tuple[int, int]) -> bytes:
    """Notches right and down; negative ones left and up."""
    across, along = (_share(notches) for notches in (dx, -dy))
    where = (round(x), round(y), *size)
    return struct.pack(">BiiHHhhI", _SCROLL, *where, across, along, 0)


def paste(number: int, any_text: str) -> bytes:
    """Put text on the phone's clipboard and paste it; answered with ``number``."""
    data = any_text.encode("utf-8")
    return struct.pack(">BqBI", _PASTE, number, 1, len(data)) + data


def _share(notches: int) -> int:
    return round(max(-1.0, min(1.0, notches / NOTCHES)) * _LARGEST)
