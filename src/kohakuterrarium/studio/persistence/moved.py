"""Point what names saved sessions by their files at where these were moved to."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import (
    is_session_file_name,
    lasting_path,
    session_key,
)
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.studio.symbionts.saved import saved_symbionts, symbionts_folder
from kohakuterrarium.utils.file.atomic import read_json, write_json


def follow_moved(moved: Mapping[Path, Path]) -> None:
    """Follow the session files that went from the keys to the values (blocking).

    The sessions that ran come back from the new place, and the Gems and Symbionts
    beside the old folder find theirs there.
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


__all__ = ["follow_moved"]
