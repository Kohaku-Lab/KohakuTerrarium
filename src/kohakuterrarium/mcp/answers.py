"""What a server answers, as the text, pictures, sounds and files that a creature gets."""

import base64
import binascii
import json
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.media.reference import image_mime
from kohakuterrarium.llm.message import (
    ContentPart,
    FilePart,
    ImagePart,
    TextPart,
)
from kohakuterrarium.mcp.sdk import field
from kohakuterrarium.utils.file.temp import user_temp_folder
from kohakuterrarium.utils.media_types import ending

NOTHING = "(no output)"
# Other names of types that servers use.
_USUAL = {
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/vnd.wave": "audio/wav",
    "audio/mp3": "audio/mpeg",
    "audio/x-m4a": "audio/mp4",
    "audio/x-flac": "audio/flac",
}


def kept_file(data: bytes, kind: str) -> Path:
    """Write ``data`` to a new file of its type, for tools that read files."""
    folder = user_temp_folder("mcp")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix="mcp_", suffix=ending(kind), dir=folder, delete=False
    ) as file:
        file.write(data)
    return Path(file.name)


def answer_of(result: Any, source: str) -> str | list[ContentPart]:
    """The content of a tool's result; ``source`` names its pictures (blocking)."""
    parts = [_content(one, source) for one in result.content or ()]
    structured = field(result, "structuredContent")
    if not parts and structured is not None:
        parts = [json.dumps(structured, ensure_ascii=False, indent=2)]
    return _together(parts) or NOTHING


def contents_of(contents: Iterable[Any], source: str) -> str | list[ContentPart]:
    """The contents of a resource, or "" (blocking)."""
    return _together([_resource(one, source) for one in contents])


def _together(parts: list[str | ContentPart]) -> str | list[ContentPart]:
    if all(isinstance(one, str) for one in parts):
        return "\n".join(parts)
    return [TextPart(text=one) if isinstance(one, str) else one for one in parts]


def _content(one: Any, source: str) -> str | ContentPart:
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
        return _binary(data, field(one, "mimeType") or "", source)
    return str(one)


def _resource(one: Any, source: str) -> str | ContentPart:
    if (text := getattr(one, "text", None)) is not None:
        return text
    return _binary(one.blob, field(one, "mimeType") or "", source)


def _binary(data: str, kind: str, source: str) -> str | ContentPart:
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
    if kind.startswith(("audio/", "video/")):
        kind = _USUAL.get(kind, kind)
        held = base64.b64encode(raw).decode("ascii")
        name = f"{source or 'mcp'}{ending(kind)}"
        return FilePart(name=name, mime=kind, data_base64=held, is_inline=True)
    path = kept_file(raw, kind)
    return f"[{kind or 'binary data'}, {len(raw)} bytes, saved to {path.as_posix()}]"


__all__ = ["NOTHING", "answer_of", "contents_of"]
