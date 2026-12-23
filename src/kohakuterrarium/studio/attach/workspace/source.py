"""A file to send to a client: one of this machine, or parts that arrive from a node."""

import mimetypes
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import WorkspaceFileError

# One message on a link; its encoding and envelope come on top.
PART_BYTES = 1024 * 1024


@dataclass(frozen=True)
class FileSource:
    """``path`` for a file of this machine, else ``parts`` with its bytes."""

    size: int
    media_type: str
    path: Path | None = None
    parts: AsyncIterator[bytes] | None = None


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


def read_part(path: Path, offset: int) -> dict[str, Any]:
    """Up to :data:`PART_BYTES` from ``offset``, and what tells whether the file changed."""
    try:
        with path.open("rb") as handle:
            handle.seek(offset)
            data = handle.read(PART_BYTES)
            stat = path.stat()
    except OSError:
        raise WorkspaceFileError("denied", f"Cannot read {path}") from None
    return {
        "data": data,
        "size": stat.st_size,
        "modified": stat.st_mtime_ns,
        "type": media_type_of(path),
    }


async def file_in_parts(
    ask: Callable[[int], Awaitable[dict[str, Any]]],
) -> FileSource:
    """The source for a file that ``ask(offset)`` reads part by part.

    A file that changes on the way ends with an error instead of mixed content.
    """
    first = await ask(0)
    size, modified = first["size"], first["modified"]

    async def parts() -> AsyncIterator[bytes]:
        part, sent = first, 0
        while sent < size:
            if part["modified"] != modified or not part["data"]:
                raise WorkspaceFileError("failed", "The file changed while it was read")
            data = part["data"][: size - sent]
            sent += len(data)
            yield data
            if sent < size:
                part = await ask(sent)

    return FileSource(size, first["type"], parts=parts())


__all__ = [
    "PART_BYTES",
    "FileSource",
    "file_here",
    "file_in_parts",
    "media_type_of",
    "read_part",
]
