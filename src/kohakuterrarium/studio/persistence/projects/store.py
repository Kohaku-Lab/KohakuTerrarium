"""Saved projects file: ``projects.json`` in the config dir, or per L4 user.

Shape: ``{"version": 1, "projects": [{"id", "path", "node", "name", "pinned",
"hidden", "added_at"}, ...]}``, and ``"sessions"`` with the marks of sessions (see
``marks``). A record may have ``"mcp_servers"`` (see ``servers``). Fields this module does not know are kept on every write. A file that is not
this shape raises :class:`ProjectsFileError` and is never overwritten. Writes are locked (thread + file lock) and atomic.
"""

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.errors import ConflictError, ProjectsFileError
from kohakuterrarium.studio.persistence.projects.paths import (
    normalize_node,
    normalize_path,
    project_id,
)
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import write_atomic
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.file.private import restrict_to_owner

FILE_VERSION = 1
# The MCP servers that every session of a project has, in its record.
SERVERS = "mcp_servers"

_T = TypeVar("_T")
_THREAD_LOCK = threading.Lock()
_file = ParsedFile(json.loads)
_LOCK_TIMEOUT_S = 10.0
_LOCK_POLL_S = 0.02


def projects_path(user_id: int | None = None) -> Path:
    """Return the shared file, or ``users/<id>/projects.json`` for an L4 user."""
    if user_id is None:
        return projects_in(None)
    return projects_in(config_dir() / "users" / str(int(user_id)))


def projects_in(data_dir: str | Path | None) -> Path:
    """The projects file of the account with the folder ``data_dir``; of KT without one."""
    return Path(data_dir or config_dir()) / "projects.json"


def _empty_document() -> dict[str, Any]:
    return {"version": FILE_VERSION, "projects": []}


def _object(document: Any, path: Path) -> dict[str, Any]:
    if not isinstance(document, dict):
        raise ProjectsFileError(
            f"Projects file is not a JSON object: {path}", path=str(path)
        )
    return document


def _validate(document: Any, path: Path) -> dict[str, Any]:
    """Return ``document`` with every record's ``id`` set from its key."""
    _object(document, path)
    records = document.setdefault("projects", [])
    if not isinstance(records, list):
        raise ProjectsFileError(
            f"Projects file has no 'projects' list: {path}", path=str(path)
        )
    for position, record in enumerate(records):
        raw_path = record.get("path") if isinstance(record, dict) else None
        raw_node = record.get("node") if isinstance(record, dict) else None
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ProjectsFileError(
                f"Project #{position} in {path} has no folder path", path=str(path)
            )
        if raw_node is not None and not isinstance(raw_node, str):
            raise ProjectsFileError(
                f"Project #{position} in {path} has a non-text node", path=str(path)
            )
        node = normalize_node(raw_node)
        _, key = normalize_path(raw_path, node)
        record["id"] = project_id(node, key)
    return document


def read_document(
    user_id: int | None = None, *, to_show: bool = False
) -> dict[str, Any]:
    """The projects document as the file has it, its records not looked at.

    A missing file is an empty document. ``to_show``: while another program holds the
    file it is what was read last.
    """
    return _read(projects_path(user_id), to_show)


def _read(path: Path, to_show: bool) -> dict[str, Any]:
    try:
        document = _file.read_to_show(path) if to_show else _file.read(path)
    except FileNotFoundError:
        return _empty_document()
    except OSError as exc:
        raise ProjectsFileError(
            f"Cannot read projects file {path}: {exc}", path=str(path)
        ) from exc
    except ValueError as exc:
        raise ProjectsFileError(
            f"Projects file is not valid JSON: {path}: {exc}", path=str(path)
        ) from exc
    return _object(document, path)


def load_document(
    user_id: int | None = None, *, to_show: bool = False
) -> dict[str, Any]:
    """:func:`read_document`, each of its records with an ``id``."""
    document = read_document(user_id, to_show=to_show)
    return _validate(document, projects_path(user_id))


def records_in(path: Path) -> list[dict[str, Any]]:
    """The records of the projects file ``path``, for who only looks at them."""
    return _validate(_read(path, True), path)["projects"]


def _acquire(lock: FileLock) -> None:
    """Take the cross-process lock, polling up to a bounded deadline."""
    deadline = time.monotonic() + _LOCK_TIMEOUT_S
    while True:
        try:
            lock.acquire()
            return
        except FileLockBusy as exc:
            if time.monotonic() >= deadline:
                raise ConflictError(
                    f"Projects file is locked by another writer: {lock.path}"
                ) from exc
            time.sleep(_LOCK_POLL_S)


def update_document(
    mutate: Callable[[dict[str, Any]], _T], *, user_id: int | None = None
) -> _T:
    """Load, ``mutate`` in place, and atomically save the projects document.

    The read-modify-write runs under one thread lock and one file lock, so
    concurrent writers never lose each other's changes. ``mutate``'s return
    value is returned; when it raises, nothing is written.
    """
    path = projects_path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(path.with_name(path.name + ".lock"))
    with _THREAD_LOCK:
        _acquire(lock)
        try:
            document = load_document(user_id)
            result = mutate(document)
            _validate(document, path)
            document["version"] = document.get("version") or FILE_VERSION
            payload = json.dumps(document, ensure_ascii=False, indent=2)
            write_atomic(path, payload.encode("utf-8"))
            if any(one.get(SERVERS) for one in document["projects"]):
                restrict_to_owner(path)
            _file.wrote(path, payload)
            return result
        finally:
            lock.release()


__all__ = [
    "FILE_VERSION",
    "SERVERS",
    "load_document",
    "projects_in",
    "projects_path",
    "read_document",
    "records_in",
    "update_document",
]
