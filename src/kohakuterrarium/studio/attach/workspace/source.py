"""A file to send to a client: one of this machine, or parts that arrive from a node."""

import mimetypes
import os
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.laboratory.delivery.pace import PIECE_BYTES, Pace
from kohakuterrarium.studio.attach.workspace.pieces import Ask, pieces_in_order

# What comes with the size of a file: all of a small one.
_HEAD_BYTES = 64 * 1024


@dataclass(frozen=True)
class FileSource:
    """``path`` for a file of this machine, else ``read(start, end)`` gives its bytes.

    ``modified`` is the time in nanoseconds of the last change of a file elsewhere.
    """

    size: int
    media_type: str
    path: Path | None = None
    read: Callable[[int, int], AsyncGenerator[bytes, None]] | None = None
    modified: int = 0


def media_type_of(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def file_here(path: Path, media_type: str | None = None) -> FileSource:
    """The source for a file of this machine that can be read now."""
    try:
        with path.open("rb"):
            size = path.stat().st_size
    except OSError:
        raise WorkspaceFileError("denied", f"Cannot read {path}") from None
    return FileSource(size, media_type or media_type_of(path), path)


def _changed() -> WorkspaceFileError:
    return WorkspaceFileError("failed", "The file changed while it was read")


def read_part(path: Path, offset: int, size: int) -> dict[str, Any]:
    """Up to ``size`` bytes from ``offset``, and what tells whether the file changed."""
    try:
        with path.open("rb") as handle:
            stat = os.fstat(handle.fileno())
            handle.seek(offset)
            data = handle.read(min(size, PIECE_BYTES))
            after = os.fstat(handle.fileno())
    except OSError:
        raise WorkspaceFileError("denied", f"Cannot read {path}") from None
    if (stat.st_mtime_ns, stat.st_size) != (after.st_mtime_ns, after.st_size):
        raise _changed()
    return {
        "data": data,
        "size": stat.st_size,
        "modified": stat.st_mtime_ns,
        "type": media_type_of(path),
    }


async def file_in_parts(ask: Ask, pace: Pace) -> FileSource:
    """The source for a file that ``ask(offset, size)`` reads part by part.

    A file that changes on the way ends with an error instead of mixed content.
    """
    first = await ask(0, _HEAD_BYTES)
    head, size, modified = first["data"], first["size"], first["modified"]

    async def read(start: int, end: int) -> AsyncGenerator[bytes, None]:
        if start < min(end, len(head)):
            yield head[start:end]
            start = min(end, len(head))
        async with aclosing(pieces_in_order(ask, start, end, pace)) as pieces:
            async for piece in pieces:
                if (piece["modified"], piece["size"]) != (modified, size):
                    raise _changed()
                start += len(piece["data"])
                yield piece["data"]
        if start < end:
            raise _changed()

    return FileSource(size, first["type"], read=read, modified=modified)


__all__ = [
    "FileSource",
    "file_here",
    "file_in_parts",
    "media_type_of",
    "read_part",
]
