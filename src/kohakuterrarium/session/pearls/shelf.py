"""What a list over many sessions shows of the pearls in one session file (blocking)."""

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import Future
from functools import partial
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.machines import MIRROR_FOLDER
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.pearls.read import (
    find_pearl,
    in_chat,
    shown_pearls,
    version_detail,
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
    """The newest version of one pearl of the session at ``path``, read-only.

    An image comes as the name of its ``artifact``.
    """
    return _read(path, partial(_newest, creature, pearl_id))


def _read(path: Path, read: Callable[[SessionStore, Path], _T]) -> _T:
    """Read the session at ``path`` through the store that writes it, or its file."""
    if (asked := _ask_running(path, read)) is not None:
        return asked.result()
    store = SessionStore.open_readonly(path)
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


def _newest(
    creature: str, pearl_id: str, store: SessionStore, _path: Path
) -> dict[str, Any]:
    found = find_pearl(store, creature, pearl_id)
    if found is None or found[0] != creature:
        raise NotFoundError("This pearl is not in the session.")
    _, pearl, version, content = found
    detail = version_detail(pearl, version, content)
    return {**detail, "number": version["number"], "artifact": version["artifact"]}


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
        "made_at": newest["made_at"],
        "made_by": pearl["versions"][0].get("made_by"),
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
