"""A merge or split whose process ended before the last of its steps (blocking).

The source of one is given up when the graph with its creatures is saved in the files
that go on. Until then it is the session, and what was copied out of it is not.
"""

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.damage import shows_damage
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PENDING, READY = "pending", "ready"


def settled(
    marker: Mapping[str, Any], find: Callable[[str], Path]
) -> Mapping[str, Any] | None:
    """What a pending ``marker`` comes to once nobody works on it any more.

    It is ready when every target has its creatures, else None: the session never went
    on there. It stays pending while a target is open or cannot be reached. ``find``
    gives the file of a noted path.
    """
    targets = marker.get("targets")
    if marker.get("state") != PENDING or not isinstance(targets, list) or not targets:
        return marker
    if not all(isinstance(one, Mapping) and one.get("path") for one in targets):
        return marker
    files = [find(one["path"]) for one in targets]
    if any(_is_open(file) or not file.parent.is_dir() for file in files):
        return marker
    needed = marker.get("agents") or () if marker.get("kind") == "merge" else ()
    if all(_has_taken_over(f, one, needed) for f, one in zip(files, targets)):
        return {**marker, "state": READY}
    return None


def note_ready(path: Path, key: str) -> None:
    """Do the step that was missing: say in the file at ``path`` that its mark is ready.

    The mark is the row ``key`` of the metadata. Without the note, the next resume
    finds the same.
    """
    try:
        store = SessionStore(path, writer_lock=True)
        try:
            store.meta[key] = {**store.meta[key], "state": READY}
        finally:
            store.close(update_status=False)
    except Exception as exc:  # noqa: BLE001 - the session goes on without it
        logger.warning("Successor not noted", path=str(path), error=str(exc))


def _is_open(file: Path) -> bool:
    """Whether this process or another one has a session open to write."""
    if live_store_for(file) is not None:
        return True
    if not file.is_file():
        return False
    try:
        release_writer_lock(acquire_writer_lock(str(file)))
    except SessionLockedError:
        return True
    return False


def _has_taken_over(
    file: Path, target: Mapping[str, Any], needed: Iterable[str]
) -> bool:
    """Whether the graph saved in ``file`` is that of ``target``, with who is ``needed``."""
    if not file.is_file():
        return False
    try:
        meta = read_session_meta(file, keys=("conversation_id", MANIFEST_KEY))
    except Exception as exc:
        if not shows_damage(exc):
            raise
        logger.warning("Session after a merge is damaged", path=str(file))
        return False
    manifest = meta.get(MANIFEST_KEY)
    if meta.get("conversation_id") != target.get("conversation_id"):
        return False
    if not isinstance(manifest, Mapping) or not manifest.get("creatures"):
        return False
    return {*needed} <= {one.get("name") for one in manifest["creatures"]}


__all__ = ["PENDING", "READY", "note_ready", "settled"]
