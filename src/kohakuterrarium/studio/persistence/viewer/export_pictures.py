"""The pictures and files of a session for an export, which has no artifact folder beside it."""

import base64
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.core.given.shelf import FILES, inline_bytes
from kohakuterrarium.core.incoming.pointing import is_pointing
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.media.reference import resolve_media_url, session_media_path
from kohakuterrarium.llm.message import content_part_from_dict

_ARTIFACT = "/api/sessions/"


def _address(part: Any) -> str:
    """The address of a picture part; empty for any other part."""
    if not isinstance(part, dict) or part.get("type") != "image_url":
        return ""
    image = part.get("image_url")
    return str((image.get("url") if isinstance(image, dict) else image) or "")


def _bytes_of(url: str, store: Any) -> str:
    """``url`` as a data URL when it is an artifact that can be read."""
    if not url.startswith(_ARTIFACT):
        return url
    find = partial(session_media_path, session_path=Path(store.path))
    return resolve_media_url(url, find)


def _with_file_bytes(part: Any, store: Any) -> Any:
    """A given file with its content; any other part, or one that is gone, as it is."""
    file = part.get("file") if isinstance(part, dict) else None
    address = str(file.get("path") or "") if isinstance(file, dict) else ""
    if not address.startswith(_ARTIFACT) or f"/artifacts/{FILES}/" not in address:
        return part
    try:
        path = session_media_path(address, session_path=Path(store.path))
        data = base64.b64encode(path.read_bytes()).decode("ascii")
    except (KTError, OSError, ValueError):
        return part
    said = {key: file[key] for key in file if key != "path"}
    return {**part, "file": {**said, "data_base64": data, "is_inline": True}}


def with_picture_bytes(content: Any, store: Any) -> Any:
    """``content`` with the bytes of its pictures and given files in place of their addresses."""
    if not isinstance(content, list):
        return content
    carried = []
    for part in content:
        url = _address(part)
        if url.startswith(_ARTIFACT):
            image, data = part["image_url"], _bytes_of(url, store)
            image = {**image, "url": data} if isinstance(image, dict) else data
            part = {**part, "image_url": image}
        carried.append(_with_file_bytes(part, store))
    return carried


def pictures_of(content: Any, store: Any) -> list[tuple[str, str]]:
    """The name of each picture in ``content``, and its data URL or an empty text."""
    found = []
    for part in content if isinstance(content, list) else ():
        if not (url := _address(part)):
            continue
        name = (part.get("meta") or {}).get("source_name")
        if not name and not url.startswith("data:"):
            name = unquote(url.rsplit("/", 1)[-1])
        data = _bytes_of(url, store)
        found.append((name or "image", data if data.startswith("data:image/") else ""))
    return found


def files_of(content: Any, store: Any) -> list[tuple[str, str]]:
    """The name of each file in ``content``, and a data URL to save it or an empty text."""
    found = []
    for raw in content if isinstance(content, list) else ():
        if not isinstance(raw, dict) or raw.get("type") != "file":
            continue
        part = content_part_from_dict(_with_file_bytes(raw, store))
        if is_pointing(part):
            continue
        try:
            held = inline_bytes(part)
        except ValueError:
            held = None
        url = "data:application/octet-stream;base64,"
        url += base64.b64encode(held or b"").decode("ascii")
        name = part.name or (part.path or "file").replace("\\", "/").rsplit("/", 1)[-1]
        found.append((name, "" if held is None else url))
    return found


__all__ = ["files_of", "pictures_of", "with_picture_bytes"]
