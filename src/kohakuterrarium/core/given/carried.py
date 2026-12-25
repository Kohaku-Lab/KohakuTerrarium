"""What a message of the user carries beside its words, as a row that waits shows it."""

import re
from typing import Any

from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    normalize_content_parts,
)


def _name_of(part: FilePart | ImagePart) -> str:
    if isinstance(part, ImagePart):
        return part.source_name or "image"
    return part.name or re.split(r"[\\/]", part.path or "")[-1] or "file"


def carried(content: Any) -> dict[str, Any]:
    """The names of the ``files`` in ``content`` and its ``text`` without them; empty
    for a message that is only words."""
    parts = normalize_content_parts(content) if isinstance(content, list) else None
    files = [one for one in parts or () if isinstance(one, (FilePart, ImagePart))]
    if not files:
        return {}
    said = [one.text for one in parts if isinstance(one, TextPart) and one.text]
    return {"files": [_name_of(one) for one in files], "text": "\n".join(said)}


__all__ = ["carried"]
