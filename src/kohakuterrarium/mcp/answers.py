"""What a server answers, as the text, pictures and files that a creature gets."""

import base64
import binascii
import json
import mimetypes
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.media.reference import image_mime
from kohakuterrarium.llm.message import ContentPart, ImagePart, TextPart
from kohakuterrarium.utils.file.temp import user_temp_folder

NOTHING = "(no output)"


def kept_file(data: bytes, kind: str) -> Path:
    """Write ``data`` to a new file of its type, for tools that read files."""
    folder = user_temp_folder("mcp")
    folder.mkdir(parents=True, exist_ok=True)
    ending = mimetypes.guess_extension(kind.partition(";")[0]) or ".bin"
    with tempfile.NamedTemporaryFile(
        prefix="mcp_", suffix=ending, dir=folder, delete=False
    ) as file:
        file.write(data)
    return Path(file.name)


def answer_of(result: Any, source: str) -> str | list[ContentPart]:
    """The content of a tool's result; ``source`` names its pictures (blocking)."""
    parts = [_content(one, source) for one in result.content or ()]
    structured = getattr(result, "structuredContent", None)
    if not parts and structured is not None:
        parts = [json.dumps(structured, ensure_ascii=False, indent=2)]
    return _together(parts) or NOTHING


def contents_of(contents: Iterable[Any], source: str) -> str | list[ContentPart]:
    """The contents of a resource, or "" (blocking)."""
    return _together([_resource(one, source) for one in contents])


def _together(parts: list[str | ImagePart]) -> str | list[ContentPart]:
    if all(isinstance(one, str) for one in parts):
        return "\n".join(parts)
    return [TextPart(text=one) if isinstance(one, str) else one for one in parts]


def _content(one: Any, source: str) -> str | ImagePart:
    if getattr(one, "type", None) == "resource_link":
        about = getattr(one, "description", None) or getattr(one, "title", None)
        told = f" - {about}" if about else ""
        return f"[resource {one.name}: {one.uri}{told}; mcp_read_resource reads it]"
    if (resource := getattr(one, "resource", None)) is not None:
        said = _resource(resource, source)
        return f"[resource {resource.uri}]\n{said}" if isinstance(said, str) else said
    if (text := getattr(one, "text", None)) is not None:
        return text
    if (data := getattr(one, "data", None)) is not None:
        return _binary(data, getattr(one, "mimeType", None) or "", source)
    return str(one)


def _resource(one: Any, source: str) -> str | ImagePart:
    if (text := getattr(one, "text", None)) is not None:
        return text
    return _binary(one.blob, one.mimeType or "", source)


def _binary(data: str, kind: str, source: str) -> str | ImagePart:
    kind = kind.lower()
    try:
        raw = base64.b64decode(data)
    except (binascii.Error, ValueError):
        return f"[{kind or 'binary data'} that cannot be read]"
    # Pictures that models take, whatever the server calls them; others become files.
    if (picture := image_mime(raw)) is not None:
        url = f"data:{picture};base64,{base64.b64encode(raw).decode('ascii')}"
        return ImagePart(url=url, detail="auto", source_type="mcp", source_name=source)
    if kind.startswith("text/") or kind == "image/svg+xml":
        return raw.decode("utf-8", errors="replace")
    path = kept_file(raw, kind)
    return f"[{kind or 'binary data'}, {len(raw)} bytes, saved to {path.as_posix()}]"


__all__ = ["NOTHING", "answer_of", "contents_of"]
