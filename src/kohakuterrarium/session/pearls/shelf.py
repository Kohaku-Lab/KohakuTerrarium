"""What a list over many sessions shows of the pearls in one session file (blocking)."""

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import Future
from functools import partial
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.errors import InvalidRequestError, KTError, NotFoundError
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.pearls.read import (
    every_pearl,
    find_version,
    in_chat,
    listed_pearl,
    one_pearl,
    shown_pearls,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    has_artifacts,
    resolve_artifact_file,
)

_T = TypeVar("_T")

EXCERPT = 280
_READ_AS_TEXT = ("doc", "code")
_SHOWS_PICTURES = ("page", "doc")


def pearls_of_file(path: Path) -> list[dict[str, Any]]:
    """The newest version of every pearl of the session at ``path``, read-only.

    A pearl's content is always an artifact, so a session without any is not opened;
    the copy of another machine's session is, because its artifacts may come later.
    One that runs in this process answers itself.
    """
    if not has_artifacts(path) and path.parent.name != MIRROR_FOLDER:
        return []
    return _read(path, _rows)


def pearl_of_file(path: Path, creature: str, pearl_id: str) -> dict[str, Any]:
    """One pearl of the session at ``path`` with its versions, read-only.

    ``state`` is what a page keeps. The pearl of another ``creature`` is found too,
    when that one has none with this id.
    """
    return _read(path, partial(_one, creature, pearl_id))


def version_of_file(
    path: Path, creature: str, pearl_id: str, version_id: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(pearl, version)`` for one version of a pearl of the session at ``path``."""
    return _read(path, partial(_version, creature, pearl_id, version_id))


def texts_of_file(path: Path) -> list[tuple[str, dict[str, Any], bytes]]:
    """``(creature, version, content)`` of every page and document at ``path``."""
    return _read(path, _texts)


def pearl_stamp(path: Path, creature: str, pearl_id: str) -> Any:
    """Something that differs once the pearl does (requires blocking).

    For a session nobody has open it is the state of its file, which is not opened.
    """
    if live_store_for(path) is not None:
        try:
            return pearl_of_file(path, creature, pearl_id)
        except NotFoundError:
            return None
    return [_file_stamp(one) for one in (path, Path(f"{path}-wal"))]


def _file_stamp(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _read(path: Path, read: Callable[[SessionStore, Path], _T]) -> _T:
    """Read the session at ``path`` through the store that writes it, or its file."""
    if (asked := _ask_running(path, read)) is not None:
        return asked.result()
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        return read(store, path)
    finally:
        store.close(update_status=False)


def _ask_running(
    path: Path, read: Callable[[SessionStore, Path], _T]
) -> Future[_T] | None:
    """The answer of the store that writes ``path`` in this process, if there is one."""
    live = live_store_for(path)
    if live is None or live.read_only:
        return None
    try:
        return live.submit(read, live, path)
    except RuntimeError:
        # It is closing; what it accepted is in the file soon.
        return None


def _one(
    creature: str, pearl_id: str, store: SessionStore, _path: Path
) -> dict[str, Any]:
    name, pearl = one_pearl(store, creature, pearl_id)
    return {"creature": name, "pearl": listed_pearl(pearl), "state": pearl["state"]}


def _version(
    creature: str, pearl_id: str, version_id: str, store: SessionStore, _path: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    return find_version(store, creature, pearl_id, version_id)


def _texts(store: SessionStore, path: Path) -> list[tuple[str, dict[str, Any], bytes]]:
    found, folder = [], artifacts_folder(path)
    for creature in store.load_meta().get("agents") or []:
        for pearl in every_pearl(store, creature):
            if pearl["kind"] not in _SHOWS_PICTURES:
                continue
            for version in pearl["versions"]:
                try:
                    file = resolve_artifact_file(folder, version["artifact"])
                    content = file.read_bytes()
                except (OSError, KTError):
                    # It has not arrived, or was deleted.
                    continue
                found.append((creature, {**version, "kind": pearl["kind"]}, content))
    return found


def _rows(store: SessionStore, path: Path) -> list[dict[str, Any]]:
    folder = artifacts_folder(path)
    return [
        _row(folder, creature, pearl)
        for creature in store.load_meta().get("agents") or []
        for pearl in shown_pearls(store, creature)
    ]


def _row(folder: Path, creature: str, pearl: dict[str, Any]) -> dict[str, Any]:
    newest = pearl["versions"][-1]
    return {
        "pearl_id": pearl["pearl_id"],
        "kind": pearl["kind"],
        "title": pearl["title"],
        "creature": creature,
        "latest": newest["number"],
        "version_id": newest["version_id"],
        "made_at": newest["made_at"],
        "made_by": pearl["versions"][0].get("made_by"),
        "by": pearl["versions"][0].get("by") or "",
        "media_type": newest.get("media_type"),
        "artifact": newest["artifact"],
        "in_chat": in_chat(pearl),
        "excerpt": _excerpt(folder, newest) if pearl["kind"] in _READ_AS_TEXT else "",
        "same_as": _fingerprint(creature, pearl),
    }


def _fingerprint(creature: str, pearl: dict[str, Any]) -> str:
    """Equal for the copies of a pearl in other sessions, until one is changed."""
    newest = pearl["versions"][-1]
    parts = [creature, pearl["pearl_id"], pearl["title"], pearl["state"]]
    parts += [newest.get(key) for key in ("number", "made_at", "artifact", "data")]
    text = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _excerpt(folder: Path, version: dict[str, Any]) -> str:
    try:
        with resolve_artifact_file(folder, version["artifact"]).open("rb") as file:
            return file.read(EXCERPT * 4).decode("utf-8", "ignore")[:EXCERPT]
    except (OSError, NotFoundError, InvalidRequestError):
        return ""
