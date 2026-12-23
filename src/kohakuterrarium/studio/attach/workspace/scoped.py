"""Files of one creature: its working directory and its session's artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted. A path
that names anything outside those two places is refused. Files attached to a
message are saved in ``attachments`` inside the working directory.
"""

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.session.store.records.artifacts import resolve_artifact_file
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.attach.workspace.files import (
    detect_language,
    upload_file,
)
from kohakuterrarium.studio.attach.workspace.machine import (
    readable_refusals,
    send_upload,
)
from kohakuterrarium.studio.attach.workspace.source import (
    FileSource,
    file_here,
    file_in_parts,
    media_type_of,
)
from kohakuterrarium.studio.node.find import find_addressed

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService

# Raises when the caller may not use a resolved path of the working directory.
PathCheck = Callable[[Path], None]

MAX_TEXT_BYTES = 2 * 1024 * 1024
# What a client may load to show it.
MAX_SHOWN_BYTES = 32 * 1024 * 1024
ATTACHMENTS_FOLDER = "attachments"

_NOT_RUNNING = (
    "not_running",
    "Start this session to use the files of its folder.",
)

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


async def _elsewhere(
    service: "TerrariumService", session_id: str, creature_id: str
) -> str:
    """The id of a creature of the session that runs on a connected machine."""
    info = await find_session_creature(service, session_id, creature_id)
    if info is None:
        raise WorkspaceFileError(*_NOT_RUNNING)
    return info.creature_id


def _locate(engine: Any, session_id: str, creature_id: str):
    """The live creature that owns the request, or a readable refusal."""
    try:
        return find_addressed(engine, session_id, creature_id)
    except KeyError:
        raise WorkspaceFileError(*_NOT_RUNNING) from None


def _working_dir(agent: Any) -> Path:
    root = str(getattr(getattr(agent, "executor", None), "_working_dir", "") or "")
    if not root:
        raise WorkspaceFileError("missing", "This creature has no working directory.")
    return Path(root)


def _new_attachment(creature: Any, name: str, check: PathCheck | None) -> Path:
    """A path in the attachments folder of ``creature`` that is not taken yet."""
    plain = _UNSAFE_NAME_RE.sub("_", Path(name.replace("\\", "/")).name).strip(" .")
    stem, suffix = Path(plain or "attachment").stem[:100], Path(plain).suffix[:20]
    root = _working_dir(creature.agent)
    number = 1
    while True:
        tail = f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}"
        path = resolve_in_root(root, f"{ATTACHMENTS_FOLDER}/{tail}")
        if check is not None:
            check(path)
        if not path.exists():
            return path
        number += 1


def _resolve(creature: Any, raw: str, check: PathCheck | None) -> Path:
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
    if check is not None:
        check(path)
    if path.is_dir():
        raise WorkspaceFileError("directory", f"{raw} is a folder.")
    if not path.is_file():
        raise WorkspaceFileError("missing", f"{raw} does not exist.")
    return path


def find(
    creature: Any, raw: str, limit: int | None, check: PathCheck | None
) -> tuple[Path, str]:
    """The file ``raw`` names and the type to send it as; HTML is sent as text."""
    path = _resolve(creature, raw, check)
    try:
        size = path.stat().st_size
    except OSError:
        raise WorkspaceFileError("denied", f"{raw} cannot be read.") from None
    if limit is not None and size > limit:
        raise _too_large(raw, limit)
    mime = media_type_of(path)
    return path, "text/plain" if mime in _ACTIVE_TYPES else mime


def _too_large(raw: str, limit: int) -> WorkspaceFileError:
    return WorkspaceFileError(
        "too_large", f"{raw} is larger than {limit // (1024 * 1024)} MB."
    )


def read_text(creature: Any, raw: str, check: PathCheck | None) -> dict[str, Any]:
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


async def read_file(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    path: str,
    *,
    check: PathCheck | None = None,
    private_closed: bool = True,
) -> dict[str, Any]:
    """Read a text file for a creature, on the machine that runs it.

    ``check`` judges a file of this machine; ``private_closed`` keeps the own data of
    another machine closed.
    """
    engine = host_engine_or_none(service)
    if engine is not None:
        creature = _locate(engine, session_id, creature_id)
        return await asyncio.to_thread(read_text, creature, path, check)
    found = await _elsewhere(service, session_id, creature_id)
    args = {"creature_id": found, "path": path, "private_closed": private_closed}
    with readable_refusals("that machine"):
        return await service.node_call("files.creature_text", args, creature=found)


async def open_file(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    path: str,
    *,
    limit: int | None = None,
    check: PathCheck | None = None,
    private_closed: bool = True,
) -> FileSource:
    """A file's bytes for a creature; ``limit`` and the rest as in :func:`read_file`."""
    engine = host_engine_or_none(service)
    if engine is not None:
        creature = _locate(engine, session_id, creature_id)
        found, mime = await asyncio.to_thread(find, creature, path, limit, check)
        return await asyncio.to_thread(file_here, found, mime)
    owner = await _elsewhere(service, session_id, creature_id)
    args = {
        "creature_id": owner,
        "path": path,
        "limit": limit,
        "private_closed": private_closed,
    }

    async def ask(offset: int) -> dict[str, Any]:
        with readable_refusals("that machine"):
            return await service.node_call(
                "files.creature_part", {**args, "offset": offset}, creature=owner
            )

    return await file_in_parts(ask)


async def save_attachment(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    name: str,
    chunks: AsyncIterator[bytes],
    *,
    check: PathCheck | None = None,
    private_closed: bool = True,
) -> dict[str, Any]:
    """Save a file attached to a message in the creature's working directory.

    The answer carries the ``path`` on the machine that runs the creature; ``check``
    and ``private_closed`` as in :func:`read_file`.
    """
    engine = host_engine_or_none(service)
    if engine is not None:
        creature = _locate(engine, session_id, creature_id)
        return await attach(creature, name, chunks, check)
    owner = await _elsewhere(service, session_id, creature_id)
    args = {"creature_id": owner, "name": name, "private_closed": private_closed}
    return await send_upload(
        service, "files.creature_attachment", args, chunks, creature=owner
    )


async def attach(
    creature: Any, name: str, chunks: AsyncIterator[bytes], check: PathCheck | None
) -> dict[str, Any]:
    """:func:`save_attachment` for a creature of this machine."""
    path = await asyncio.to_thread(_new_attachment, creature, name, check)
    saved = await upload_file(str(path), chunks)
    return {**saved, "path": str(path)}
