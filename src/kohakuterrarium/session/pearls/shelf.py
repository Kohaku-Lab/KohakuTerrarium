"""What a list over many sessions shows of the pearls in one session file (blocking)."""

from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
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

    A pearl's content is always an artifact, so a session without any is not opened.
    """
    if not has_artifacts(path):
        return []
    live = live_store_for(path)
    if live is not None:
        live.flush()
    store = SessionStore.open_readonly(path)
    try:
        return [
            _row(artifacts_folder(path), creature, pearl)
            for creature in store.load_meta().get("agents") or []
            for pearl in list_pearls(store, creature)
        ]
    finally:
        store.close(update_status=False)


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
