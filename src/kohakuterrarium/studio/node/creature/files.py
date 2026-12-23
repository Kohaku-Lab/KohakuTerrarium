"""Read files on behalf of one creature: its working directory and its session's artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted. A path
that names anything outside those two places is refused. The asker sees the
resolved path first and reads exactly the one it approved.
"""

import asyncio
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.session.store.records.artifacts import resolve_artifact_file
from kohakuterrarium.studio.attach.workspace.files import detect_language
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.limits import is_open

MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_RAW_BYTES = 32 * 1024 * 1024

_ARTIFACT_URL_RE = re.compile(r"/api/sessions/[^/?#]+/artifacts/([^?#]+)")
_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]+:")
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
        resolved = (root / path).resolve()
        resolved.relative_to(root.resolve())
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


def _artifact(agent: Any, raw: str) -> Path | None:
    """The file of an artifact address, or ``None`` when ``raw`` is none."""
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
    return None


def _named(agent: Any, raw: str) -> Path:
    """The path in the working directory that ``raw`` names, whether or not it is there."""
    root = str(getattr(getattr(agent, "executor", None), "_working_dir", "") or "")
    if not root:
        raise WorkspaceFileError("missing", "This creature has no working directory.")
    path = resolve_in_root(Path(root), raw)
    if not is_open(path):
        raise WorkspaceFileError("denied", f"{raw} is not open to your account.")
    return path


def _resolve(agent: Any, raw: str, approved: str | None) -> Path:
    """The regular file ``raw`` names; it must still be the ``approved`` one."""
    if (artifact := _artifact(agent, raw)) is not None:
        return artifact
    path = _named(agent, raw)
    if approved is not None and str(path) != approved:
        raise WorkspaceFileError("denied", f"{raw} cannot be read.")
    if path.is_dir():
        raise WorkspaceFileError("directory", f"{raw} is a folder.")
    if not path.is_file():
        raise WorkspaceFileError("missing", f"{raw} does not exist.")
    return path


def _load(
    agent: Any, raw: str, limit: int, approved: str | None
) -> tuple[Path, bytes, float]:
    path = _resolve(agent, raw, approved)
    try:
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
        modified = path.stat().st_mtime
    except OSError:
        raise WorkspaceFileError("denied", f"{raw} cannot be read.") from None
    if len(data) > limit:
        raise WorkspaceFileError(
            "too_large", f"{raw} is larger than {limit // (1024 * 1024)} MB."
        )
    return path, data, modified


def _read_text(agent: Any, raw: str, approved: str | None) -> dict[str, Any]:
    path, data, modified = _load(agent, raw, MAX_TEXT_BYTES, approved)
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


def _read_raw(agent: Any, raw: str, approved: str | None) -> dict[str, Any]:
    path, data, _ = _load(agent, raw, MAX_RAW_BYTES, approved)
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    media_type = "text/plain" if mime in _ACTIVE_TYPES else mime
    return {"data": data, "media_type": media_type}


@node_op("creatures.locate_file")
async def locate_file(service: Any, *, creature_id: str, path: str) -> str | None:
    """The full path of a file of the working directory; ``None`` for an artifact."""
    agent = service.engine.get_creature(creature_id).agent

    def locate() -> str | None:
        return None if _artifact(agent, path) is not None else str(_named(agent, path))

    return await asyncio.to_thread(locate)


@node_op("creatures.read_file")
async def read_file(
    service: Any, *, creature_id: str, path: str, approved: str | None, raw: bool
) -> dict[str, Any]:
    """A text file with its metadata, or with ``raw`` its bytes and media type."""
    agent = service.engine.get_creature(creature_id).agent
    return await asyncio.to_thread(
        _read_raw if raw else _read_text, agent, path, approved
    )
