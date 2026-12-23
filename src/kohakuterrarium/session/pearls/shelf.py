"""What a list over many sessions shows of the pearls in one session file (blocking)."""

from concurrent.futures import Future
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.machines import MIRROR_FOLDER
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    has_artifacts,
    resolve_artifact_file,
)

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
    if (asked := _ask_running(path)) is not None:
        return asked.result()
    store = SessionStore.open_readonly(path)
    try:
        return _rows(store, path)
    finally:
        store.close(update_status=False)


def _ask_running(path: Path) -> Future[list[dict[str, Any]]] | None:
    """The rows from the store that writes ``path`` in this process, if there is one."""
    live = live_store_for(path)
    if live is None or live.read_only:
        return None
    try:
        return live.submit(_rows, live, path)
    except RuntimeError:
        # It is closing; what it accepted is in the file soon.
        return None


def _rows(store: SessionStore, path: Path) -> list[dict[str, Any]]:
    folder = artifacts_folder(path)
    return [
        _row(folder, creature, pearl)
        for creature in store.load_meta().get("agents") or []
        for pearl in list_pearls(store, creature)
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
        "media_type": newest["media_type"],
        "artifact": newest["artifact"],
        "excerpt": _excerpt(folder, newest) if pearl["kind"] in _READ_AS_TEXT else "",
    }


def _excerpt(folder: Path, version: dict[str, Any]) -> str:
    try:
        with resolve_artifact_file(folder, version["artifact"]).open("rb") as file:
            return file.read(EXCERPT * 4).decode("utf-8", "ignore")[:EXCERPT]
    except (OSError, NotFoundError, InvalidRequestError):
        return ""
