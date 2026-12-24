"""Prepare local image references against explicit session paths or URL resolvers."""

import base64
import re
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from kohakuterrarium.errors import (
    ArtifactDeletedError,
    MediaReferenceError,
    NotFoundError,
)
from kohakuterrarium.llm.media.played import PART_TYPES, VIDEO, kind_of
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    carried_name,
    resolve_artifact_file,
    was_deleted,
)
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.limits import require_open
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
_ARTIFACT_URL_RE = re.compile(r"^/api/sessions/(?P<sid>[^/]+)/artifacts/(?P<path>.+)$")
_NO_PICTURE = "application/octet-stream"
# What the model reads where a picture was that the user deleted.
DELETED_PICTURE = "[The user deleted this picture.]"
_GONE_RECORDING = "[This recording is not there any more.]"
_ARTIFACT_MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
    ".svg": "image/svg+xml",
    ".heif": "image/heif",
    ".heic": "image/heic",
    ".avif": "image/avif",
}


_session_path: ContextVar[Path | None] = ContextVar("media_session_path", default=None)


@contextmanager
def session_media_scope(path: str | Path | None):
    """Bind artifact ownership to provider execution and its awaited worker tasks."""
    token = _session_path.set(Path(path) if path is not None else None)
    try:
        yield
    finally:
        _session_path.reset(token)


def current_media_session_path() -> Path | None:
    """Return the session location bound to this provider execution context."""
    return _session_path.get()


@contextmanager
def store_media_scope(store: Any):
    """Bind the session file of ``store``; without one the current binding stays."""
    path = getattr(store, "path", None) or current_media_session_path()
    with session_media_scope(path):
        yield


def written_path(url: str) -> str:
    """The path in a ``file://`` reference, as the system it came from writes it."""
    path = unquote(urlparse(url).path)
    return path[1:] if re.match(r"/[A-Za-z]:", path) else path


def artifact_reference(url: str) -> tuple[str, str] | None:
    """Decode an artifact URL into a safe namespace and relative filename."""
    match = _ARTIFACT_URL_RE.match(url)
    if not match:
        return None
    namespace = unquote(match.group("sid"))
    if namespace in {".", ".."} or any(
        separator in namespace for separator in ("/", "\\", ":")
    ):
        raise ValueError("Invalid artifact session namespace")
    return namespace, unquote(match.group("path"))


def file_reference_path(url: str) -> Path | None:
    """Return the path of a local file URL, excluding files of other computers."""
    if not isinstance(url, str) or not url.startswith("file://"):
        return None
    try:
        if urlparse(url).netloc.lower() not in ("", "localhost"):
            return None
        path = coerce_fs_path(url)
    except ValueError:
        return None
    return None if str(path).startswith(("\\\\", "//")) else path


def open_file_path(url: str) -> Path | None:
    """:func:`file_reference_path`; one that the limits in force close raises."""
    path = file_reference_path(url)
    if path is not None:
        require_open(path)
    return path


def session_media_path(url: str, *, session_path: Path) -> Path | None:
    """Resolve local file or artifact URLs within an explicit session root.

    A file that came along from another machine goes before one of this disk, and
    the session's own copy stands in for an artifact of a session that is gone.
    Raises :class:`ArtifactDeletedError` for one the user deleted from the session,
    and :class:`ClosedPathError` for a file that is closed to the account.
    """
    own = artifacts_folder(session_path)
    if file_reference_path(url) is not None:
        carried = own / carried_name(written_path(url))
        return carried if carried.is_file() else open_file_path(url)
    reference = artifact_reference(url)
    if reference is None:
        return None
    namespace, filename = reference
    if was_deleted(own, filename):
        raise ArtifactDeletedError("the user deleted this file")
    try:
        return resolve_artifact_file(
            session_path.parent / f"{namespace}.artifacts", filename
        )
    except NotFoundError:
        return resolve_artifact_file(own, filename)


def image_mime(data: bytes) -> str | None:
    """Identify raster MIME types by signature without decoding pixels."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def media_type(path: Path, data: bytes) -> str:
    """The MIME type of the media file ``path`` that holds ``data``."""
    return image_mime(data) or _ARTIFACT_MIME_BY_EXT.get(
        path.suffix.lower(), _NO_PICTURE
    )


def require_picture(url: str, path: Path, data: bytes) -> None:
    """Refuse a ``file://`` address in a conversation that names no picture."""
    if url.startswith("file://") and media_type(path, data) == _NO_PICTURE:
        raise ValueError(f"no picture: {path.name}")


def resolve_media_url(url: str, path_resolver: Callable[[str], Path | None]) -> str:
    """Inline a local media URL, preserving the reference on resolution failure."""
    if not isinstance(url, str) or not url.startswith(("/api/sessions/", "file://")):
        return url
    try:
        path = path_resolver(url)
        if path is None:
            return url
        data = path.read_bytes()
        require_picture(url, path, data)
    except ArtifactDeletedError:
        return url
    except Exception as exc:
        logger.warning(
            "Media reference resolve failed — sending as-is",
            url=url,
            error=str(exc),
            exc_info=True,
        )
        return url
    return (
        f"data:{media_type(path, data)};base64,{base64.b64encode(data).decode('ascii')}"
    )


def is_deleted_media(url: str, path_resolver: Callable[[str], Path | None]) -> bool:
    """Whether the user deleted the file of a local media URL."""
    try:
        path_resolver(url)
    except ArtifactDeletedError:
        return True
    except (OSError, ValueError, NotFoundError):
        return False
    return False


def _prepared_recording(
    part: dict[str, Any], path_resolver: Callable[[str], Path | None]
) -> dict[str, Any]:
    """A sound or a video with its bytes in it; words when its file is gone."""
    held = part.get(part["type"])
    url = held.get("url") if isinstance(held, dict) else None
    if not isinstance(url, str) or not url.startswith(("file://", "/api/sessions/")):
        return part
    try:
        path = path_resolver(url)
        data = path.read_bytes() if path is not None else None
    except (ArtifactDeletedError, NotFoundError, OSError, ValueError) as exc:
        logger.warning("A recording cannot be played", url=url, error=str(exc))
        data = None
    if data is None:
        return {"type": "text", "text": _GONE_RECORDING}
    mime = "audio/wav" if held.get("format") == "wav" else "audio/mpeg"
    mime = "video/mp4" if kind_of(part) == VIDEO else mime
    inline = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    return {**part, part["type"]: {**held, "url": inline}}


def prepare_image_urls(
    messages: list[dict[str, Any]], path_resolver: Callable[[str], Path | None]
) -> list[dict[str, Any]]:
    """Prepare effective media blocks without modifying historical references.

    Words take the place of a picture the user deleted.
    """
    any_changed = False
    out = []
    for msg in messages:
        content = msg.get("content")
        if not isinstance(content, list):
            out.append(msg)
            continue
        new_content = []
        msg_changed = False
        for part in content:
            if isinstance(part, dict) and part.get("type") in PART_TYPES:
                new_content.append(_prepared_recording(part, path_resolver))
                msg_changed = msg_changed or new_content[-1] is not part
                continue
            if (
                isinstance(part, dict)
                and part.get("type") == "image_url"
                and isinstance(part.get("image_url"), (dict, str))
            ):
                image = part["image_url"]
                url = image.get("url") if isinstance(image, dict) else image
                resolved = (
                    resolve_media_url(url, path_resolver)
                    if isinstance(url, str)
                    else url
                )
                if isinstance(resolved, str) and resolved.startswith(
                    ("file://", "/api/sessions/")
                ):
                    if is_deleted_media(url, path_resolver):
                        new_content.append({"type": "text", "text": DELETED_PICTURE})
                        msg_changed = True
                        continue
                    raise MediaReferenceError(
                        f"Required local media is unavailable: {url}. "
                        "Restore the file or supply the image again. For missing "
                        "images in completed older turns, inspect /repair-images."
                    )
                if resolved is not url and resolved != url:
                    new_content.append(
                        {
                            **part,
                            "image_url": (
                                {**image, "url": resolved}
                                if isinstance(image, dict)
                                else resolved
                            ),
                        }
                    )
                    msg_changed = True
                    continue
            new_content.append(part)
        out.append({**msg, "content": new_content} if msg_changed else msg)
        any_changed |= msg_changed
    return out if any_changed else messages


def resolve_session_image_urls(
    messages: list[dict], *, session_path: str | Path
) -> list[dict]:
    """Prepare request images using an explicit session's filesystem location."""
    paths = partial(session_media_path, session_path=Path(session_path))
    return prepare_image_urls(messages, paths)
