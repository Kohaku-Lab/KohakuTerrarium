"""Put the pictures of a channel message into it before it goes to another machine."""

import base64
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ArtifactDeletedError, KTError
from kohakuterrarium.llm.media.preparation import shrink_image
from kohakuterrarium.llm.media.reference import (
    DELETED_PICTURE,
    file_reference_path,
    media_type,
    require_picture,
    session_media_path,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# One message carries them, and other messages wait behind it.
_PICTURE_BYTES = 2 * 1024 * 1024
# What may stay when a picture cannot be made smaller.
_LARGEST_BYTES = 8 * 1024 * 1024
_LOCAL = ("file://", "/api/sessions/")


def with_pictures(content: Any, session_path: str | None) -> Any:
    """``content`` with every picture of this machine as bytes, large ones made smaller.

    A picture that cannot be read becomes a note; the receiver could not read it either.
    """
    if not isinstance(content, list):
        return content
    return [_carried(part, session_path) for part in content]


def _carried(part: Any, session_path: str | None) -> Any:
    if not isinstance(part, dict) or part.get("type") != "image_url":
        return part
    image = part.get("image_url")
    url = image.get("url") if isinstance(image, dict) else image
    if not isinstance(url, str) or not url.startswith(_LOCAL):
        return part
    try:
        path = (
            session_media_path(url, session_path=Path(session_path))
            if session_path
            else file_reference_path(url)
        )
        if path is None:
            raise ValueError("no file of this machine")
        content = path.read_bytes()
        require_picture(url, path, content)
        data, mime = shrink_image(content, _PICTURE_BYTES)
        if len(data) > _LARGEST_BYTES:
            raise ValueError(f"{len(data)} bytes that cannot be made smaller")
    except ArtifactDeletedError:
        return {"type": "text", "text": DELETED_PICTURE}
    except (KTError, OSError, ValueError) as exc:
        logger.warning("picture not sent along", url=url, error=str(exc))
        name = url.rsplit("/", 1)[-1]
        return {"type": "text", "text": f"[The picture {name} could not be sent along]"}
    carried = f"data:{mime or media_type(path, data)};base64,{base64.b64encode(data).decode('ascii')}"
    image = {**image, "url": carried} if isinstance(image, dict) else carried
    return {**part, "image_url": image}


__all__ = ["with_pictures"]
