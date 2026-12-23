"""Files of one creature: its working directory and its session's artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted. A path
that names anything outside those two places is refused. The asker sees the
resolved path first and reads or saves exactly the one it approved. Files attached
to a message are saved in ``attachments`` inside the working directory.
"""

import asyncio
import mimetypes
import re
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import unquote

from fastapi import HTTPException

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.session.store.records.artifacts import resolve_artifact_file
from kohakuterrarium.studio.attach.workspace.files import (
    detect_language,
    upload_file,
)
from kohakuterrarium.terrarium.service.node.registry import node_op, node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.utils.limits import is_open

MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_RAW_BYTES = 32 * 1024 * 1024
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


def _new_attachment(agent: Any, name: str) -> Path:
    """A path in the attachments folder of ``agent`` that is not taken yet."""
    plain = _UNSAFE_NAME_RE.sub("_", Path(name.replace("\\", "/")).name).strip(" .")
    stem, suffix = Path(plain or "attachment").stem[:100], Path(plain).suffix[:20]
    number = 1
    while True:
        tail = f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}"
        path = _named(agent, f"{ATTACHMENTS_FOLDER}/{tail}")
        if not path.exists():
            return path
        number += 1


def _approved_attachment(agent: Any, approved: str) -> Path:
    """``approved`` once more, which must still be in the attachments folder."""
    path = _named(agent, approved)
    if str(path) != approved or path.parent != _named(agent, ATTACHMENTS_FOLDER):
        raise WorkspaceFileError("denied", f"{approved} cannot be written.")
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


@node_op("creatures.new_attachment")
async def new_attachment(service: Any, *, creature_id: str, name: str) -> str:
    """The full path where an attachment called ``name`` can be saved."""
    agent = service.engine.get_creature(creature_id).agent
    return str(await asyncio.to_thread(_new_attachment, agent, name))


async def _received(port: NodePort) -> AsyncIterator[bytes]:
    """The parts of a file as the caller sends them, each acknowledged once used."""
    while "data" in (frame := await port.receive()):
        yield frame["data"]
        await port.send({"taken": len(frame["data"])})


@node_stream("creatures.write_attachment")
async def write_attachment(
    service: Any, port: NodePort, *, creature_id: str, path: str
) -> None:
    """Save the ``data`` frames up to one without; the last answer is ``saved``."""
    agent = service.engine.get_creature(creature_id).agent
    target = await asyncio.to_thread(_approved_attachment, agent, path)
    port.ready()
    try:
        saved = await upload_file(str(target), _received(port), any_size=True)
    except HTTPException as exc:
        raise WorkspaceFileError("denied", str(exc.detail)) from exc
    await port.send({"saved": {**saved, "path": str(target)}})
