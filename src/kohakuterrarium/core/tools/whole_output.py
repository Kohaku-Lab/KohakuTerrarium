"""Files with the whole output of calls whose answer shows only a part of it."""

import os
import tempfile
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.temp import user_temp_folder
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How much of such a file a reader gets at once.
PIECE_BYTES = 1024 * 1024


def new_output_file(name: str) -> Any:
    """A new file for the output of the tool ``name``, open for bytes; it stays."""
    folder = user_temp_folder("output")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = "".join(c if c.isalnum() else "_" for c in name)[:40]
    return tempfile.NamedTemporaryFile(
        prefix=f"{name or 'output'}_", suffix=".log", dir=folder, delete=False
    )


def keep_whole(text: str, name: str) -> str:
    """Write ``text`` to a file and return its path, empty when that fails (blocking)."""
    try:
        with new_output_file(name) as file:
            file.write(text.encode("utf-8", "replace"))
    except OSError as e:
        logger.warning("Could not keep the whole output", tool_name=name, error=str(e))
        return ""
    return file.name


def has_whole(path: str) -> bool:
    """Whether ``path`` is a file of :func:`new_output_file` that is here."""
    file = Path(path)
    return file.parent == user_temp_folder("output") and file.is_file()


def read_whole_from(path: str, at: int) -> dict[str, Any] | None:
    """A piece of a file of :func:`new_output_file` from the byte ``at`` on (blocking).

    ``{text, next, size}``; ``next`` is where the following piece begins, ``None`` behind
    the last one. ``None`` for any other file and for one that is not here.
    """
    if not has_whole(path):
        return None
    try:
        with open(path, "rb") as source:
            size = os.fstat(source.fileno()).st_size
            source.seek(at)
            data = source.read(PIECE_BYTES)
    except OSError:
        return None
    if at + len(data) < size:
        data = _up_to_a_line(data)
    end = at + len(data)
    text = data.decode("utf-8", "replace")
    return {"text": text, "next": end if end < size else None, "size": size}


def _up_to_a_line(data: bytes) -> bytes:
    """``data`` to the end of its last whole line, else of its last whole sign."""
    if line := data.rfind(b"\n") + 1:
        return data[:line]
    for back in range(1, min(4, len(data))):
        if data[-back] & 0xC0 != 0x80:
            return data[:-back] if data[-back] >= 0xC0 else data
    return data


def shown_file(path: str) -> str:
    """``path`` as every tool and shell takes it."""
    return path.replace("\\", "/") if os.name == "nt" else path


__all__ = [
    "has_whole",
    "keep_whole",
    "new_output_file",
    "read_whole_from",
    "shown_file",
]
