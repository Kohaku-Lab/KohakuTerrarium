"""The files a conversation names: on the machine of a creature, and its artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted: what the caller
may not read is refused, and so is a share that is not part of the working directory.
"""

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.llm.media.stored import resolve_artifact_file
from kohakuterrarium.studio.attach.workspace.files import (
    detect_language,
    require_within,
    upload_file,
)
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.file.look import file_tag
from kohakuterrarium.utils.media_types import media_type

# Raises when the caller may not use a resolved path of the working directory.
PathCheck = Callable[[Path], None]

MAX_TEXT_BYTES = 2 * 1024 * 1024

_ARTIFACT_URL_RE = re.compile(r"/api/sessions/[^/?#]+/artifacts/([^?#]+)")
_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]+:")
_UNSAFE_NAME_RE = re.compile(r'[<>:"|?*\x00-\x1f]')
_ACTIVE_TYPES = frozenset({"text/html", "application/xhtml+xml"})


def resolve_from(root: Path, raw: str) -> Path:
    """The path ``raw`` names, starting at ``root``; it may lead out of it.

    A share outside ``root`` is refused before anything connects to its server.
    """
    text = raw.strip()
    if not text or "\0" in text:
        raise WorkspaceFileError("invalid", "The file path is not valid.")
    on_share = text.replace("\\", "/").startswith("//")
    if on_share and not _lexically_inside(root, text):
        raise _outside(text)
    if _SCHEME_RE.match(text) or _names_a_stream(root, text):
        raise WorkspaceFileError("invalid", f"{text} is not a file path.")
    try:
        path = Path(text).expanduser() if text[:2] in ("~/", "~\\") else Path(text)
        return real_path(root / path)
    except (OSError, RuntimeError, ValueError):
        raise WorkspaceFileError("invalid", "The file path is not valid.") from None


def resolve_in_root(root: Path, raw: str) -> Path:
    """:func:`resolve_from`; anything not inside ``root`` is refused."""
    path = resolve_from(root, raw)
    if not path.is_relative_to(real_path(root)):
        raise _outside(raw.strip())
    return path


def is_artifact(raw: str) -> bool:
    """Whether ``raw`` names something that a session keeps."""
    return _ARTIFACT_URL_RE.fullmatch(raw.strip()) is not None


def _outside(text: str) -> WorkspaceFileError:
    return WorkspaceFileError(
        "outside", f"{text} is outside this creature's working directory."
    )


def _lexically_inside(root: Path, text: str) -> bool:
    """Whether ``text`` stays under ``root`` by its spelling alone."""
    path = Path(text)
    return ".." not in path.parts and path.is_relative_to(root)


def _names_a_stream(root: Path, text: str) -> bool:
    """Whether a Windows path carries a ``:`` after its drive (``file.txt:stream``)."""
    if not isinstance(root, PureWindowsPath):
        return False
    path = PureWindowsPath(text)
    return ":" in text[len(path.drive) :]


def _working_dir(agent: Any) -> Path:
    root = str(getattr(getattr(agent, "executor", None), "_working_dir", "") or "")
    if not root:
        raise WorkspaceFileError("missing", "This creature has no working directory.")
    return Path(root)


def _new_path(creature: Any, name: str, folder: str, check: PathCheck) -> Path:
    """A path in ``folder`` of ``creature``'s working directory that is not taken yet."""
    plain = _UNSAFE_NAME_RE.sub("_", Path(name.replace("\\", "/")).name).strip(" .")
    stem, suffix = Path(plain or "attachment").stem[:100], Path(plain).suffix[:20]
    root = _working_dir(creature.agent)
    number = 1
    while True:
        tail = f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}"
        path = resolve_in_root(root, f"{folder or '.'}/{tail}")
        check(path)
        if not path.exists():
            return path
        number += 1


def _resolve(creature: Any, raw: str, check: PathCheck) -> Path:
    """The regular file ``raw`` names for ``creature``."""
    agent = creature.agent
    artifact = _ARTIFACT_URL_RE.fullmatch(raw.strip())
    if artifact:
        artifacts = getattr(
            getattr(agent, "session_store", None), "artifacts_dir", None
        )
        try:
            if artifacts is None:
                raise WorkspaceFileError("missing", "This session has no artifacts.")
            return resolve_artifact_file(Path(artifacts), unquote(artifact[1]))
        except WorkspaceFileError:
            raise
        except KTError:
            raise WorkspaceFileError(
                "missing", "The artifact is not part of this session."
            ) from None
    path = resolve_from(_working_dir(agent), raw)
    check(path)
    if path.is_dir():
        raise WorkspaceFileError("directory", f"{raw} is a folder.")
    if not path.is_file():
        raise WorkspaceFileError("missing", f"{raw} does not exist.")
    return path


def find(
    creature: Any,
    raw: str,
    limit: int | None,
    check: PathCheck,
    within: str | None = None,
) -> tuple[Path, str]:
    """The file ``raw`` names and the type to send it as; HTML is sent as text.

    One that does not lie ``within`` a folder is refused.
    """
    path = _resolve(creature, raw, check)
    # A name below the folder of an artifact leads nowhere else.
    if within is not None and not (is_artifact(raw) and raw.startswith(within or " ")):
        folder = resolve_from(_working_dir(creature.agent), within or ".")
        require_within(path, folder)
    try:
        size = path.stat().st_size
    except OSError:
        raise WorkspaceFileError("denied", f"{raw} cannot be read.") from None
    if limit is not None and size > limit:
        raise _too_large(raw, limit)
    mime = media_type(path)
    return path, "text/plain" if mime in _ACTIVE_TYPES else mime


def _too_large(raw: str, limit: int) -> WorkspaceFileError:
    return WorkspaceFileError(
        "too_large", f"{raw} is larger than {limit // (1024 * 1024)} MB."
    )


def read_text(creature: Any, raw: str, check: PathCheck) -> dict[str, Any]:
    """The text file ``raw`` names, with the metadata of the unscoped read."""
    path = _resolve(creature, raw, check)
    try:
        stat = path.stat()
        with path.open("rb") as handle:
            data = handle.read(MAX_TEXT_BYTES + 1)
    except OSError:
        raise WorkspaceFileError("denied", f"{raw} cannot be read.") from None
    if len(data) > MAX_TEXT_BYTES:
        raise _too_large(raw, MAX_TEXT_BYTES)
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = None
    if content is None or "\0" in content:
        raise WorkspaceFileError("binary", f"{raw} is not a text file.")
    return {
        "path": str(path),
        "content": content,
        "size": len(data),
        "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        "tag": file_tag(stat.st_mtime_ns, stat.st_size),
        "language": detect_language(path),
    }


async def save_new(
    creature: Any,
    name: str,
    chunks: AsyncIterator[bytes],
    check: PathCheck,
    folder: str,
) -> dict[str, Any]:
    """Save a new file in ``folder`` of the working directory; the answer has its ``path``."""
    path = await asyncio.to_thread(_new_path, creature, name, folder, check)
    saved = await upload_file(str(path), chunks)
    return {**saved, "path": str(path)}
