"""Point what names files by their paths at where these were moved to."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import (
    is_session_file_name,
    lasting_path,
    session_key,
)
from kohakuterrarium.studio.gems.saved import GEM_FILE, gems_folder, saved_gems
from kohakuterrarium.studio.raising.record import FILE as STUDIO_FILE
from kohakuterrarium.studio.raising.record import studio_folder
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.studio.symbionts.saved import saved_symbionts, symbionts_folder
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moved import (
    Place,
    follow,
    has_moved,
    here,
    note_place,
    now_at,
    pure_path,
)

logger = get_logger(__name__)

# Below a config folder: a session of everybody, and one of an account.
_SESSION_DEPTHS = (4, 2)


def follow_moved(moved: Mapping[Path, Path]) -> None:
    """Follow the session files that went from the keys to the values (blocking).

    The sessions that ran come back from the new place, and the Gems and Symbionts
    beside the old folder find theirs there, as Studio does beside either.
    """
    if not moved:
        return
    places = {session_key(old): new for old, new in moved.items()}
    registry = live_sessions()
    for row in registry.rows():
        if new := places.get(session_key(row["path"])):
            registry.move(row["path"], new.with_name(Path(row["path"]).name))
    for folder in {old.parent for old in moved}:
        for home in (
            *saved_gems(gems_folder(folder)),
            *saved_symbionts(symbionts_folder(folder)),
        ):
            for record in home.glob("*.json"):
                _follow_in(record, places)
    for folder in {path.parent for pair in moved.items() for path in pair}:
        if (record := studio_folder(folder) / STUDIO_FILE).is_file():
            _follow_in(record, places)


def note_home() -> None:
    """Note where KT is, and where it was before it noted that by itself (blocking)."""
    note_place(*(_places_before() if config_path().is_dir() else ()))


def follow_home() -> None:
    """Note where KT is; after it was moved, what ran and its Gems are here too (blocking).

    Saved sessions and settings stay as they are: their paths are followed when they
    are read.
    """
    note_home()
    if not has_moved():
        return
    live_sessions().follow(_file_now)
    for record in _records():
        known = read_json(record)
        if (now := follow(known)) != known:
            write_json(record, now)
            logger.info("Followed to its new place", record=str(record))


def _file_now(session: str) -> Path | None:
    now = now_at(session)
    return Path(now) if now != session and os.path.isfile(now) else None


def _records() -> list[Path]:
    """The records of every Gems and Symbiont and of Studio, also those of accounts."""
    home = config_path()
    sessions = [Path(here().sessions), *home.glob("users/*/sessions")]
    kept = [
        folder
        for one in sessions
        for folder in (
            *saved_gems(gems_folder(one)),
            *saved_symbionts(symbionts_folder(one)),
        )
    ]
    raised = [studio_folder(one) / STUDIO_FILE for one in sessions]
    return [
        *(record for folder in kept for record in folder.glob("*.json")),
        *filter(Path.is_file, raised),
    ]


def _places_before() -> list[Place]:
    """Places KT was at before it noted them, known by sessions that are here now."""
    named = [row["path"] for row in live_sessions().rows()]
    for record in _records():
        if record.name == GEM_FILE and isinstance(gem := read_json(record), dict):
            named.append(str(gem.get("session_path") or ""))
    found = {place: None for path in named if path and (place := _place_of(path))}
    return list(found)


def _place_of(session: str) -> Place | None:
    """The place whose session file ``session`` was, if this KT has that file now."""
    path = pure_path(session)
    home = config_path()
    for depth in _SESSION_DEPTHS:
        folder = path.parents[depth - 1] if len(path.parts) > depth else None
        if folder is None or not home.joinpath(*path.parts[-depth:]).is_file():
            continue
        if now_at(session) != session or Path(session).exists():
            return None
        user = str(folder.parent) if folder.name == ".kohakuterrarium" else ""
        return Place(str(folder), user, str(path.parent))
    return None


def _follow_in(record: Path, places: Mapping[str, Path]) -> None:
    known = read_json(record)
    if (now := _pointed(known, places)) != known:
        write_json(record, now)


def _pointed(value: Any, places: Mapping[str, Path]) -> Any:
    """``value`` with every path of a moved session in it changed, also as a key."""
    match value:
        case str():
            new = (
                places.get(session_key(value)) if is_session_file_name(value) else None
            )
            return lasting_path(new) if new else value
        case list():
            return [_pointed(one, places) for one in value]
        case dict():
            return {
                _pointed(key, places): _pointed(one, places)
                for key, one in value.items()
            }
    return value


__all__ = ["follow_home", "follow_moved", "note_home"]
