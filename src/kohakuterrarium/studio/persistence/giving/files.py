"""Where a picture that a Pearl names lies in the working folder of its creature."""

import ntpath
import posixpath
from collections.abc import Mapping
from pathlib import PurePath, PurePosixPath, PureWindowsPath
from typing import Any
from urllib.parse import quote, unquote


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


def leads_out(folder: str, name: str) -> bool:
    """Whether the path ``name``, from ``folder`` on, is of a file that is not in it."""
    name = unquote(name)
    if not folder or name.startswith("~"):
        return True
    kind = path_kind(folder)
    plain = (ntpath if kind is PureWindowsPath else posixpath).normpath
    return not kind(plain(kind(folder) / name)).is_relative_to(plain(folder))


def path_kind(folder: str) -> type[PurePath]:
    """The kind of path of the machine that ``folder`` is on."""
    windows = "\\" in folder or PureWindowsPath(folder).drive
    return PureWindowsPath if windows else PurePosixPath


def with_place(content: bytes, name: str, place: str) -> bytes:
    """The text of a pearl with ``place`` where it writes ``name``, quoted or not."""
    for written in dict.fromkeys((name, unquote(name))):
        content = content.replace(written.encode(), quote(place).encode())
    return content


def data_with_places(data: Any, places: Mapping[str, str]) -> Any:
    """What a page was given, with the place of each name of ``places`` for it."""
    if isinstance(data, str):
        for name, place in places.items():
            data = data.replace(name, quote(place) if name != unquote(name) else place)
        return data
    if isinstance(data, Mapping):
        return {key: data_with_places(value, places) for key, value in data.items()}
    if isinstance(data, (list, tuple)):
        return [data_with_places(value, places) for value in data]
    return data


__all__ = ["data_with_places", "leads_out", "path_kind", "place_below", "with_place"]
