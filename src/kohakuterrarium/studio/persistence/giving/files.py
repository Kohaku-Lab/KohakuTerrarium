"""The pictures of the working folder that a Pearl shows, and where a copy keeps them.

A page or a document names them by their path in that folder, or by the whole path. A
copy has them among its artifacts, by the creature whose folder it was.
"""

import json
import re
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Any
from urllib.parse import quote, unquote

from markdown_it import MarkdownIt

from kohakuterrarium.session.store.records.artifacts import artifacts_folder

_FOLDER = "folder"
_NAMED = re.compile(
    r"[\"'(=]\s*([^\"'()<>\n]+?\.(?:png|jpe?g|gif|webp|svg|avif|bmp))(?=[\"')\s>])",
    re.IGNORECASE,
)
# Two letters and more: ``C:`` begins a path.
_ELSEWHERE = re.compile(r"[\\/]{2}|/api/|[a-z][a-z0-9+.-]+:", re.IGNORECASE)


def pictures_shown(kind: str, text: str, data: Any = None) -> list[str]:
    """The paths of the pictures that a pearl shows, as it names them."""
    match kind:
        case "page":
            if data is not None:
                text += json.dumps(data, ensure_ascii=False, default=str)
            names = [found[1].strip() for found in _NAMED.finditer(text)]
        case "doc":
            names = [
                str(part.attrs.get("src") or "")
                for block in MarkdownIt().parse(text)
                for part in block.children or ()
                if part.type == "image"
            ]
        case _:
            names = []
    return [name for name in dict.fromkeys(names) if name and not _is_elsewhere(name)]


def _is_elsewhere(name: str) -> bool:
    return bool(_ELSEWHERE.match(name))


def place_below(folder: str, name: str) -> str | None:
    """Where the file ``name`` of a pearl lies below ``folder``; ``None`` if elsewhere."""
    path = unquote(name).replace("\\", "/")
    if PureWindowsPath(path).drive or path.startswith(("/", "~")):
        kind = path_kind(folder)
        if not folder or not kind(path).is_relative_to(folder):
            return None
        path = kind(path).relative_to(folder).as_posix()
    parts = [part for part in path.split("/") if part not in ("", ".")]
    return None if not parts or ".." in parts else "/".join(parts)


def path_kind(folder: str) -> type[PurePath]:
    """The kind of path of the machine that ``folder`` is on."""
    windows = "\\" in folder or PureWindowsPath(folder).drive
    return PureWindowsPath if windows else PurePosixPath


def with_place(content: bytes, name: str, place: str) -> bytes:
    """The text of a pearl that names a picture by its ``place``, not by a whole path."""
    if place_below("", name) is not None:
        return content
    for written in (name, unquote(name)):
        content = content.replace(written.encode(), quote(place).encode())
    return content


def kept_as(creature: str, place: str) -> str:
    """The artifact that has what is at ``place`` in the folder of ``creature``."""
    return f"{_FOLDER}/{quote(creature, safe='')}/{place}"


def kept_file(session: Path, creature: str, name: str) -> Path | None:
    """The file ``name`` that came with the copy at ``session`` (requires blocking).

    One of a creature that has another name since is found when no other has a file so.
    """
    place = place_below("", name)
    if place is None:
        return None
    artifacts = artifacts_folder(session)
    file = artifacts / kept_as(creature, place)
    if file.is_file():
        return file
    folders = artifacts / _FOLDER
    others = folders.iterdir() if folders.is_dir() else ()
    found = [one / place for one in others if (one / place).is_file()]
    return found[0] if len(found) == 1 else None


__all__ = [
    "kept_as",
    "kept_file",
    "path_kind",
    "pictures_shown",
    "place_below",
    "with_place",
]
