"""The end of deleted conversations: what is left of them goes, and all that they kept
(blocking)."""

import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.put_aside.files import DELETED, Entry, clear_going, drop
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store.records.guests import GUESTS, guests_in
from kohakuterrarium.session.vault.aside import forget as forget_kept
from kohakuterrarium.studio.persistence.artifacts.use import is_shown_by_others
from kohakuterrarium.studio.persistence.deleted import note_deleted
from kohakuterrarium.studio.persistence.deletion import (
    WorkerCopy,
    copy_deleted,
    note_copy,
)
from kohakuterrarium.studio.persistence.kept_keys import drop_unused, keys_of
from kohakuterrarium.studio.persistence.kin import Relations
from kohakuterrarium.studio.persistence.projects.marks import forget_marks
from kohakuterrarium.studio.persistence.recently_deleted.putting import ids_of
from kohakuterrarium.studio.persistence.store import session_targets_of
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.budding.copies import births_in, tidy_left
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Ended:
    """What went for good: the ``names`` of the sessions and all their ``ids``, the copies
    of other machines that still have to go, and the agents outside KT that had a place.
    """

    names: tuple[str, ...] = ()
    ids: frozenset[str] = frozenset()
    workers: tuple[WorkerCopy, ...] = ()
    guests: frozenset[str] = frozenset()
    # The titles of those that stay, because somebody reads their files.
    held: tuple[str, ...] = ()


def end(found: Sequence[Entry], session_dir: Path, user_id: int | None) -> Ended:
    """Delete these deletions of ``session_dir``, whose marks ``user_id`` has, for good."""
    names, ids, workers, guests, held, gone = [], set(), [], set(), [], []
    for entry in found:
        files = entry.session_files()
        births = [own for path in files for own in births_in(path)]
        keys = keys_of(*files)
        metas = [_meta(path) for path in files]
        # Noted first: a machine that is away deletes its copy when it is back.
        noted = [
            note_copy(
                WorkerCopy(
                    one["node"],
                    tuple(one["session_ids"]),
                    not entry.about.get("pictures_stay"),
                ),
                session_dir,
            )
            for one in entry.about.get("copies") or ()
        ]
        note_deleted(session_dir, ids_of(entry))
        try:
            drop(entry)
        except OSError as error:
            logger.warning(
                "A deleted conversation is in use and stays",
                folder=str(entry.folder),
                error=str(error),
            )
            held.append(str(entry.about.get("title") or entry.names[-1]))
            for copy in noted:
                copy_deleted(session_dir, copy)
            continue
        workers += noted
        gone.append(entry)
        # One of these names may be that of another session by now.
        names += [
            one for one in entry.names if not session_targets_of(one, session_dir)
        ]
        ids |= {str(meta.get("session_id") or "") for meta in metas} - {""}
        ids |= {*entry.names}
        for meta in metas:
            if not meta.get(SUCCESSOR_KEY):
                guests |= {*guests_in(meta)}
        origins = [session_dir / path.relative_to(entry.folder) for path in files]
        for path in origins:
            if not path.exists():
                forget_kept(path)
        drop_unused(keys, *files)
        tidy_left(births, [session_dir])
    for entry in gone:
        _end_pictures(entry)
    if names:
        forget_marks(names, user_id=user_id)
    clear_going(session_dir / DELETED)
    return Ended(
        tuple(names), frozenset(ids), tuple(workers), frozenset(guests), tuple(held)
    )


def _end_pictures(entry: Entry) -> None:
    """Delete those that stayed in the session folder, once no other session shows them."""
    if not entry.about.get("pictures_stay"):
        return
    own = [Relations.from_dict(one) for one in entry.about.get("relations") or ()]
    if is_shown_by_others(own, entry.root):
        return
    for one in entry.families:
        for place in (one.current, *one.older):
            folder = artifacts_folder(entry.came_from(place))
            if folder.is_dir() and normalize_session_stem(place) == one.name:
                shutil.rmtree(folder, ignore_errors=True)


def _meta(path: Path) -> dict[str, Any]:
    try:
        keys = ("session_id", GUESTS, SUCCESSOR_KEY)
        return dict(read_session_meta(path, keys=keys))
    except Exception as error:  # noqa: BLE001 - a damaged file goes too
        logger.info("Ended without its ids", path=str(path), error=str(error))
        return {}


__all__ = ["Ended", "end"]
