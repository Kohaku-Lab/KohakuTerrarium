"""Prepare local image references against explicit session paths or URL resolvers."""

import base64
import re
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial
from pathlib import Path, PurePath
from typing import Any
from urllib.parse import unquote, urlparse

from kohakuterrarium.errors import (
    ArtifactDeletedError,
    MediaReferenceError,
    NotFoundError,
)
from kohakuterrarium.llm.media.played import PART_TYPES, VIDEO, kind_of
from kohakuterrarium.llm.media.stored import (
    artifacts_folder,
    carried_name,
    resolve_artifact_file,
    was_deleted,
)
from kohakuterrarium.utils.async_utils import Bound, Setting
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.path import file_reference_path
from kohakuterrarium.utils.limits import require_open
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
_ARTIFACT_URL_RE = re.compile(r"^/api/sessions/(?P<sid>[^/]+)/artifacts/(?P<path>.+)$")
_NO_PICTURE = "application/octet-stream"
# What the model reads where a picture was that the user deleted.
DELETED_PICTURE = "[The user deleted this picture.]"
# The same for one that the model saw before and whose file cannot be read now.
_GONE_PICTURE = "This picture can no longer be read"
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


def media_session(path: str | Path | None) -> Setting:
    """What :func:`session_media_scope` sets."""
    return _session_path, Path(path) if path is not None else None


def session_media_scope(path: str | Path | None) -> Bound:
    """Bind artifact ownership to provider execution and its awaited worker tasks."""
    return Bound(media_session(path))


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


def _is_local(url: Any) -> bool:
    return isinstance(url, str) and url.startswith(("/api/sessions/", "file://"))


def _inlined(url: str, path_resolver: Callable[[str], Path | None]) -> str | None:
    """The file of a local media URL as a data URL; None when it names no file here."""
    path = path_resolver(url)
    if path is None:
        return None
    data = read_all(path)
    require_picture(url, path, data)
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{media_type(path, data)};base64,{encoded}"


def resolve_media_url(url: str, path_resolver: Callable[[str], Path | None]) -> str:
    """Inline a local media URL, preserving the reference on resolution failure."""
    if not _is_local(url):
        return url
    try:
        return _inlined(url, path_resolver) or url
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
        data = read_all(path) if path is not None else None
    except (ArtifactDeletedError, NotFoundError, OSError, ValueError) as exc:
        logger.warning("A recording cannot be played", url=url, error=str(exc))
        data = None
    if data is None:
        return {"type": "text", "text": _GONE_RECORDING}
    mime = "audio/wav" if held.get("format") == "wav" else "audio/mpeg"
    mime = "video/mp4" if kind_of(part) == VIDEO else mime
    inline = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    return {**part, part["type"]: {**held, "url": inline}}


def last_answer(messages: list[dict[str, Any]]) -> int:
    """Where the last answer of the model is; the model knows all up to it. -1 without
    one."""
    roles = [message.get("role") for message in messages]
    return max((at for at, role in enumerate(roles) if role == "assistant"), default=-1)


def _prepared_picture(
    part: dict[str, Any],
    path_resolver: Callable[[str], Path | None],
    answered: bool,
) -> dict[str, Any]:
    """A picture with its bytes in it; words when it was deleted or, once
    ``answered``, when its file cannot be read."""
    image = part.get("image_url")
    url = image.get("url") if isinstance(image, dict) else image
    if not _is_local(url):
        return part
    fault = None
    try:
        inline = _inlined(url, path_resolver)
    except ArtifactDeletedError:
        return {"type": "text", "text": DELETED_PICTURE}
    except Exception as exc:
        inline, fault = None, exc
    if inline is not None:
        held = {**image, "url": inline} if isinstance(image, dict) else inline
        return {**part, "image_url": held}
    if answered:
        logger.debug("An earlier picture is left out", url=url, error=str(fault))
        name = PurePath(written_path(url)).name
        return {"type": "text", "text": f"[{_GONE_PICTURE}: {name}]"}
    raise MediaReferenceError(
        f"Required local media is unavailable: {url}. "
        "Restore the file or supply the image again."
    ) from fault


def prepare_image_urls(
    messages: list[dict[str, Any]],
    path_resolver: Callable[[str], Path | None],
    *,
    answered: bool | None = None,
) -> list[dict[str, Any]]:
    """Prepare effective media blocks without modifying historical references.

    Words take the place of a picture the user deleted, and of one that cannot be
    read any more if the model has answered since or made it itself; any other such
    picture raises :class:`MediaReferenceError`. ``answered`` says it for ``messages``
    that are only a part of the conversation.
    """
    answer = last_answer(messages)
    out = []
    for at, message in enumerate(messages):
        content = message.get("content")
        if not isinstance(content, list):
            out.append(message)
            continue
        before = at <= answer if answered is None else answered
        prepared = []
        for part in content:
            kind = part.get("type") if isinstance(part, dict) else None
            if kind in PART_TYPES:
                part = _prepared_recording(part, path_resolver)
            elif kind == "image_url":
                part = _prepared_picture(part, path_resolver, before)
            prepared.append(part)
        same = all(new is old for new, old in zip(prepared, content))
        out.append(message if same else {**message, "content": prepared})
    same = all(new is old for new, old in zip(out, messages))
    return messages if same else out


def resolve_session_image_urls(
    messages: list[dict], *, session_path: str | Path
) -> list[dict]:
    """Prepare request images using an explicit session's filesystem location."""
    paths = partial(session_media_path, session_path=Path(session_path))
    return prepare_image_urls(messages, paths)
