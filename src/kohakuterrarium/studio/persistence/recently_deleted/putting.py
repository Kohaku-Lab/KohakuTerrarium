"""Put the sessions of one row of the list aside, and bring them back (blocking)."""

import time
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER, REMOVED_KEY
from kohakuterrarium.session.mirror.files import SAVED_PATHS_FILE
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.put_aside.files import (
    DELETED,
    Entry,
    Family,
    bring_back,
    entries,
    label_of,
    put,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.repair.mend import damaged_files
from kohakuterrarium.session.search.index_files import index_files
from kohakuterrarium.session.store.owners import OWNERS_KEY, owners_of
from kohakuterrarium.studio.persistence.artifacts.use import (
    count_files,
    shown_elsewhere,
)
from kohakuterrarium.studio.persistence.kin import Relations
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.studio.persistence.recently_deleted.guests import end_visits
from kohakuterrarium.studio.persistence.session_index.current import (
    EntriesSoFar,
    current_index,
)
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.store import (
    files_beside,
    held_for_deletion,
    purge_index_entries,
    session_targets_of,
)
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.disk_room import runs_short

logger = get_logger(__name__)

_DAY = 24 * 3600


def put_row(
    names: Sequence[str],
    session_dir: Path,
    *,
    joined: Collection[str] = (),
    copies: Iterable[dict[str, Any]] = (),
    ids: Collection[str] = (),
) -> tuple[Entry, list[Path]] | None:
    """Put the sessions ``names`` aside as one, and return where their files were.

    The first one leads the row, and those of ``joined`` had been joined into the others.
    ``copies`` are those of other machines, which stay there until the end, and ``ids``
    what the sessions may be known by. None when no session has one of these names.
    Raises when somebody writes one of them, and then all stay.
    """
    targets = {name: session_targets_of(name, session_dir) for name in names}
    targets = {name: files for name, files in targets.items() if files}
    if not targets:
        return None
    every = [path for files in targets.values() for path in files]
    lead = current_file(next(iter(targets.values()))[0])
    said = _said_of(lead, session_dir)
    count, size = count_files(every)
    with held_for_deletion(every):
        shared = shown_elsewhere(every)
        families = [
            _family(name, files, session_dir, pictures=not shared)
            for name, files in targets.items()
        ]
        moved = [session_dir / place for one in families for place in _places(one)]
        size += sum(_size(path) for path in moved if path.is_file())
        now = time.time()
        about = {
            "at": now,
            **said,
            "joined": [name for name in targets if name in joined],
            "removed": [
                name for name in targets if name in joined and _left(name, targets)
            ],
            "files": 0 if shared else count,
            "bytes": size,
            "pictures_stay": shared,
            "relations": [_relations(path) for path in every],
            "copies": list(copies),
            "ids": sorted(ids),
            "continued": _continued(every, session_dir),
        }
        # Those that were joined first, the leading one last.
        entry = put(
            session_dir / DELETED,
            label_of(now, said["title"] or lead.stem),
            families[::-1],
            about,
        )
    purge_index_entries(every, session_dir)
    for path in every:
        _live.forget(path)
    return entry, every


def _left(name: str, targets: Mapping[str, Sequence[Path]]) -> bool:
    """Whether a session is there because it was removed from a team, and not joined."""
    try:
        file = current_file(targets[name][0])
        return bool(read_session_meta(file, keys=(REMOVED_KEY,)).get(REMOVED_KEY))
    except Exception as error:  # noqa: BLE001 - a damaged one is deleted too
        logger.info("Deleted without what it was", session=name, error=str(error))
        return False


def frees_now(names: Sequence[str], session_dir: Path) -> int:
    """The bytes that these sessions take, when the disk runs short and they would stay
    on it for the days that are set; else 0."""
    if not days_kept() or not runs_short(session_dir):
        return 0
    targets = [session_targets_of(name, session_dir) for name in names]
    every = [path for files in targets for path in files]
    beside = {file for path in every for file in files_beside(path)}
    pictures = 0 if shown_elsewhere(every) else count_files(every)[1]
    return pictures + sum(_size(file) for file in beside if file.is_file())


def _places(one: Family) -> list[str]:
    return [*one.older, one.current, *one.beside]


def _family(
    name: str, files: Sequence[Path], session_dir: Path, *, pictures: bool
) -> Family:
    """Everything of one session that goes along."""
    current = current_file(files[0])
    if current not in files:
        current = files[0]
    older = [file for path in files if path != current for file in files_beside(path)]
    beside = [file for file in files_beside(current) if file != current]
    beside += [file for path in files for file in damaged_files(path)]
    # A session folder on a share has its indexes on this computer, where they stay.
    beside += [
        file
        for path in files
        for file in index_files(path)
        if file.is_relative_to(session_dir)
    ]
    for path in files:
        if pictures and (folder := artifacts_folder(path)).is_dir():
            beside.append(folder)
    return Family.of(session_dir, name, current, older, beside)


def _said_of(path: Path, session_dir: Path) -> dict[str, Any]:
    """What a list says of the session in ``path``, as far as that can be read."""
    try:
        entry = EntriesSoFar(session_dir).of(path)
        owners = owners_of(read_session_meta(path, keys=(OWNERS_KEY,)))
    except Exception as error:  # noqa: BLE001 - a damaged one is deleted too
        logger.info("Deleted without its title", path=str(path), error=str(error))
        entry, owners = None, []
    return {
        "title": " ".join(entry.shown.split())[:200] if entry else "",
        "config": _config_of(entry) if entry else "",
        "last_active": entry.last_active if entry else "",
        "owners": owners,
    }


def _config_of(entry: SessionIndexEntry) -> str:
    return entry.terrarium_name or next(iter(entry.agents), "")


def _relations(path: Path) -> dict[str, list[str]]:
    try:
        return Relations.read(path).to_dict()
    except Exception:  # noqa: BLE001 - of a damaged one its name is known
        return Relations.of(path, {}).to_dict()


def _continued(files: Collection[Path], session_dir: Path) -> dict[str, str]:
    """The sessions of machines that go on in one of ``files``, each with its place."""
    here = {path.resolve(): path for path in files}
    listed = PathList(session_dir / MIRROR_FOLDER / SAVED_PATHS_FILE).items()
    return {
        session_id: here[found].relative_to(session_dir).as_posix()
        for session_id, path in listed
        if (found := current_file(path).resolve()) in here
    }


def _size(path: Path) -> int:
    try:
        return path.lstat().st_size
    except OSError:
        return 0


def deleted_in(session_dir: Path) -> list[Entry]:
    """The deletions of ``session_dir`` that can be taken back, the oldest first."""
    return entries(session_dir / DELETED)


def ids_of(entry: Entry) -> set[str]:
    """What the sessions of a deletion may be known by."""
    return {*entry.names, *(entry.about.get("ids") or ())}


def row_of(entry: Entry, days: int) -> dict[str, Any]:
    """The row of a list for one deletion; ``until`` is the time of its end."""
    about = entry.about
    joined = about.get("joined") or ()
    lead = next(one for one in reversed(entry.names))
    return {
        "id": entry.id,
        "name": lead,
        "names": [name for name in entry.names if name not in joined],
        "title": about.get("title") or "",
        "config": about.get("config") or "",
        "last_active": about.get("last_active") or "",
        "deleted_at": about["at"],
        "until": about["at"] + days * _DAY,
        "joined": len(joined) - len(about.get("removed") or ()),
        "files": about.get("files") or 0,
        "bytes": about.get("bytes") or 0,
        "nodes": [one["node"] for one in about.get("copies") or ()],
    }


def is_over(entry: Entry, days: int, now: float | None = None) -> bool:
    """Whether the days of ``entry`` have passed."""
    return entry.about["at"] + days * _DAY <= (time.time() if now is None else now)


def take_back(entry: Entry) -> dict[str, Path]:
    """Bring the sessions of ``entry`` back; the file of each, by the name it had.

    One whose name somebody else has by now comes back with another one. Agents outside
    KT that were in them are so no more.
    """
    back = bring_back(entry)
    for path in back.values():
        end_visits(path)
    listed = PathList(entry.root / MIRROR_FOLDER / SAVED_PATHS_FILE)
    for session_id, path in continued_by(entry, back).items():
        listed.add(session_id, path)
    try:
        current_index(entry.root)
    except Exception as error:  # noqa: BLE001 - the next list looks again
        logger.warning("Index not up to date after a return", error=str(error))
    return back


def continued_by(entry: Entry, back: dict[str, Path]) -> dict[str, Path]:
    """The sessions of machines that go on in the files that are ``back``."""
    current = {one.current: back[one.name] for one in entry.families}
    return {
        session_id: current[place]
        for session_id, place in (entry.about.get("continued") or {}).items()
        if place in current
    }


def find(session_dirs: Iterable[Path], ids: Collection[str]) -> list[Entry]:
    """The deletions ``ids`` in these folders; raises ``NotFoundError`` when none is there."""
    found = [
        one for folder in session_dirs for one in deleted_in(folder) if one.id in ids
    ]
    if not found:
        raise NotFoundError("This conversation is not among the deleted ones")
    return found


__all__ = [
    "continued_by",
    "deleted_in",
    "find",
    "frees_now",
    "ids_of",
    "is_over",
    "put_row",
    "row_of",
    "take_back",
]
