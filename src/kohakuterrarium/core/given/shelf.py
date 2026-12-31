"""Files a creature is given or makes, written once into the folder of its session."""

import base64
import hashlib
import re
from itertools import count
from pathlib import Path
from typing import Any

from kohakuterrarium.core.incoming.pointing import is_pointing
from kohakuterrarium.llm.message import FilePart, ImagePart
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.media_types import ending

FILES = "given_files"
_STEM_CHARS, _SUFFIX_CHARS = 60, 20


def file_name(given: str) -> str:
    """``given`` as the name of a file on any system."""
    name = given.replace("\\", "/").rpartition("/")[2]
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(". ") or "file"
    suffix = Path(name).suffix[:_SUFFIX_CHARS]
    stem = name[: -len(suffix)] if suffix else name
    return f"{stem[:_STEM_CHARS].rstrip('. ') or 'file'}{suffix}"


def inline_bytes(part: FilePart) -> bytes | None:
    """The bytes a file part carries itself; None when it names a file."""
    if part.path or is_pointing(part):
        return None
    if part.data_base64 is not None:
        return base64.b64decode(part.data_base64)
    return None if part.content is None else part.content.encode("utf-8")


def picture_bytes(part: ImagePart) -> bytes | None:
    """The bytes a picture carries itself; None when it names a file."""
    head, comma, data = part.url.partition(",")
    is_inline = head.startswith("data:") and head.endswith(";base64")
    return base64.b64decode(data) if is_inline and comma else None


def picture_name(part: ImagePart) -> str:
    """The name of an inline picture as a file, with an ending that tells its type."""
    name = file_name(part.source_name or "picture")
    kind = part.url[len("data:") :].partition(";")[0]
    return name if Path(name).suffix else f"{name}{ending(kind, '.png')}"


def numbered(name: str, number: int) -> str:
    """The name of the ``number``-th file that is called ``name``."""
    suffix = Path(name).suffix
    return name if number == 1 else f"{Path(name).stem} ({number}){suffix}"


def keep_file(raw: bytes, name: str, shelf: Any) -> tuple[str, Path]:
    """Write a given file into ``shelf`` once; its name there and its path (blocking).

    A copy that somebody changed there stays as it is.
    """
    name = file_name(name)
    folder = f"{FILES}/{hashlib.sha256(raw).hexdigest()}"
    for number in count(1):
        called = numbered(name, number)
        path = shelf.artifacts_dir / folder / called
        if not path.exists():
            return f"{folder}/{called}", shelf.write_artifact(f"{folder}/{called}", raw)
        if path.is_file() and read_all(path) == raw:
            return f"{folder}/{called}", path


def called(part: FilePart) -> str:
    """The name of an inline file, with an ending that tells its type."""
    name = file_name(part.name or "file")
    return name if Path(name).suffix else f"{name}{ending(part.mime or '', '')}"


__all__ = [
    "FILES",
    "called",
    "file_name",
    "inline_bytes",
    "keep_file",
    "numbered",
    "picture_bytes",
    "picture_name",
]
