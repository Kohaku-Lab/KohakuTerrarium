"""The pictures of a session for an export, which has no artifact folder beside it."""

from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.llm.media.reference import resolve_media_url, session_media_path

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


def with_picture_bytes(content: Any, store: Any) -> Any:
    """``content`` with the bytes of its pictures in place of their addresses."""
    if not isinstance(content, list):
        return content
    carried = []
    for part in content:
        url = _address(part)
        if url.startswith(_ARTIFACT):
            image, data = part["image_url"], _bytes_of(url, store)
            image = {**image, "url": data} if isinstance(image, dict) else data
            part = {**part, "image_url": image}
        carried.append(part)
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


__all__ = ["pictures_of", "with_picture_bytes"]
