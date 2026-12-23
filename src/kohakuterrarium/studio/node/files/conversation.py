"""The files a conversation names: a creature's working directory and its artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted. A path
that names anything outside those two places is refused. Files attached to a
message are saved in ``attachments`` inside the working directory.
"""

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.session.store.records.artifacts import resolve_artifact_file
from kohakuterrarium.studio.attach.workspace.files import (
    detect_language,
    upload_file,
)
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.media_types import media_type

# Raises when the caller may not use a resolved path of the working directory.
PathCheck = Callable[[Path], None]

MAX_TEXT_BYTES = 2 * 1024 * 1024
ATTACHMENTS_FOLDER = "attachments"

_ARTIFACT_URL_RE = re.compile(r"/api/sessions/[^/?#]+/artifacts/([^?#]+)")
_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]+:")
_UNSAFE_NAME_RE = re.compile(r'[<>:"|?*\x00-\x1f]')
_ACTIVE_TYPES = frozenset({"text/html", "application/xhtml+xml"})


def resolve_in_root(root: Path, raw: str) -> Path:
    """Resolve ``raw`` against ``root``; anything not inside ``root`` is refused."""
    text = raw.strip()
    if not text or "\0" in text:
        raise WorkspaceFileError("invalid", "The file path is not valid.")
    outside = WorkspaceFileError(
        "outside", f"{text} is outside this creature's working directory."
    )
    on_share = text.replace("\\", "/").startswith("//")
    if on_share and not _lexically_inside(root, text):
        raise outside
    if _SCHEME_RE.match(text) or _names_a_stream(root, text):
        raise WorkspaceFileError("invalid", f"{text} is not a file path.")
    try:
        path = Path(text).expanduser() if text[:2] in ("~/", "~\\") else Path(text)
        resolved = real_path(root / path)
        resolved.relative_to(real_path(root))
    except ValueError:
        raise outside from None
    except (OSError, RuntimeError):
        raise WorkspaceFileError("invalid", "The file path is not valid.") from None
    return resolved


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


def _new_attachment(creature: Any, name: str, check: PathCheck) -> Path:
    """A path in the attachments folder of ``creature`` that is not taken yet."""
    plain = _UNSAFE_NAME_RE.sub("_", Path(name.replace("\\", "/")).name).strip(" .")
    stem, suffix = Path(plain or "attachment").stem[:100], Path(plain).suffix[:20]
    root = _working_dir(creature.agent)
    number = 1
    while True:
        tail = f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}"
        path = resolve_in_root(root, f"{ATTACHMENTS_FOLDER}/{tail}")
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
    path = resolve_in_root(_working_dir(agent), raw)
    check(path)
    if path.is_dir():
        raise WorkspaceFileError("directory", f"{raw} is a folder.")
    if not path.is_file():
        raise WorkspaceFileError("missing", f"{raw} does not exist.")
    return path


def find(
    creature: Any, raw: str, limit: int | None, check: PathCheck
) -> tuple[Path, str]:
    """The file ``raw`` names and the type to send it as; HTML is sent as text."""
    path = _resolve(creature, raw, check)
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
        with path.open("rb") as handle:
            data = handle.read(MAX_TEXT_BYTES + 1)
        modified = path.stat().st_mtime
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
        "modified": datetime.fromtimestamp(modified, tz=timezone.utc).isoformat(),
        "language": detect_language(path),
    }


async def attach(
    creature: Any, name: str, chunks: AsyncIterator[bytes], check: PathCheck
) -> dict[str, Any]:
    """Save a file attached to a message for ``creature``; the answer has its ``path``."""
    path = await asyncio.to_thread(_new_attachment, creature, name, check)
    saved = await upload_file(str(path), chunks)
    return {**saved, "path": str(path)}
