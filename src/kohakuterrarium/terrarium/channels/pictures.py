"""Files for the pictures of recorded channel messages, for a creature to open."""

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.given.files import inline_bytes, keep_file
from kohakuterrarium.core.tools.output import materialize_image_part
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.media.reference import session_media_path
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    normalize_content_parts,
)

if TYPE_CHECKING:
    from kohakuterrarium.session.store import SessionStore

FOLDER = "channels"


def _file_of(part: Any, store: "SessionStore") -> Path | None:
    """The file of a picture or attachment on this machine; None without one."""
    if isinstance(part, FilePart):
        if (raw := inline_bytes(part)) is not None:
            return keep_file(raw, part.name or "", store)[1]
        address = part.path or ""
    else:
        stem = Path(part.source_name).stem if part.source_name else None
        kept = materialize_image_part(part, store, subdir=FOLDER, stem_hint=stem)
        address = kept.url
    try:
        path = session_media_path(address, session_path=Path(store.path))
    except (KTError, ValueError):
        return None
    if path is None and isinstance(part, FilePart):
        path = Path(address) if address else None
    return path if path is not None and path.is_file() else None


def _named(part: Any, store: "SessionStore") -> Any:
    if not isinstance(part, (ImagePart, FilePart)):
        return part
    path = _file_of(part, store)
    if path is None:
        return part
    image = isinstance(part, ImagePart)
    name = part.source_name if image else part.name
    kind = f"{'image' if image else 'file'} {name or ''}".strip()
    return TextPart(text=f"[{kind}: {path}]")


def with_files(message: Mapping[str, Any], store: "SessionStore") -> dict[str, Any]:
    """``message`` with the path of its file for each picture and attachment.

    One that is only in the record is written to the artifacts of the session.
    """
    content = message.get("content")
    if not isinstance(content, list):
        return dict(message)
    parts = normalize_content_parts(content) or []
    return {**message, "content": [_named(part, store) for part in parts]}


__all__ = ["with_files"]
