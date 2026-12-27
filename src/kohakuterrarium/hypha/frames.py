"""The frames on a line: a JSON head and bytes behind it.

Read by both ends, so this module needs the standard library alone.
"""

import json
import struct
from collections.abc import Callable
from typing import Any

SIZES = struct.Struct(">II")
# Of one frame; what is larger goes in pieces.
MAX_HEAD, MAX_BODY = 16 * 1024 * 1024, 32 * 1024 * 1024
PIECE = 256 * 1024


class BrokenFrameError(ValueError):
    """Bytes that are no frame."""


def frame(head: dict[str, Any], body: bytes = b"") -> bytes:
    """One frame as bytes."""
    raw = json.dumps(head, ensure_ascii=False, separators=(",", ":"), default=str)
    data = raw.encode("utf-8", "replace")
    if len(data) > MAX_HEAD or len(body) > MAX_BODY:
        raise BrokenFrameError(f"a frame of {len(data) + len(body)} bytes is too large")
    return SIZES.pack(len(data), len(body)) + data + body


def sizes(raw: bytes) -> tuple[int, int]:
    """The two lengths a frame begins with."""
    head, body = SIZES.unpack(raw)
    if head > MAX_HEAD or body > MAX_BODY:
        raise BrokenFrameError(f"a frame of {head + body} bytes is too large")
    return head, body


def parsed(raw: bytes) -> dict[str, Any]:
    """The head of a frame."""
    try:
        head = json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise BrokenFrameError("a frame has no JSON head") from error
    if not isinstance(head, dict):
        raise BrokenFrameError("the head of a frame is no object")
    return head


def read_frame(read: Callable[[int], bytes]) -> tuple[dict[str, Any], bytes] | None:
    """The next frame that ``read`` gives; None at the end (blocking)."""
    raw = read(SIZES.size)
    if len(raw) < SIZES.size:
        return None
    head, body = sizes(raw)
    data = read(head)
    rest = read(body) if body else b""
    if len(data) < head or len(rest) < body:
        return None
    return parsed(data), rest


__all__ = [
    "MAX_BODY",
    "PIECE",
    "SIZES",
    "BrokenFrameError",
    "frame",
    "parsed",
    "read_frame",
    "sizes",
]
