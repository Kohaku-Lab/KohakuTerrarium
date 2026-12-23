"""Which session stands in a list for one that was merged into another."""

from collections.abc import Callable, Hashable, Iterable
from pathlib import Path
from typing import TypeVar

from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.target import SUCCESSOR_KEY, merged_into
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Name = TypeVar("Name", bound=Hashable)


def home_of(name: Name, following: Callable[[Name], Name | None]) -> Name:
    """The session at the end of the merges of ``name``; itself when they form a loop.

    ``following`` gives the one a session went into, or None when that is not there.
    """
    seen = [name]
    while (after := following(seen[-1])) is not None:
        if after in seen:
            return name
        seen.append(after)
    return seen[-1]


def listed_files(
    files: Iterable[Path], every: Iterable[Path], limit: int | None = None
) -> dict[Path, list[Path]]:
    """``files`` as a list shows them: each session with those that went into it.

    ``every`` has the file in use of all sessions. Files are read only until there
    are ``limit`` sessions.
    """
    by_name = {normalize_session_stem(path): path for path in every}

    def following(path: Path) -> Path | None:
        try:
            meta = read_session_meta(path, keys=(SUCCESSOR_KEY,))
        except Exception as error:
            logger.warning("Session not read", path=str(path), error=str(error))
            return None
        after = merged_into(meta)
        return by_name.get(normalize_session_stem(after)) if after else None

    listed: dict[Path, list[Path]] = {}
    for path in files:
        home = home_of(path, following)
        if home not in listed and len(listed) == limit:
            break
        inside = listed.setdefault(home, [])
        if home != path:
            inside.append(path)
    return listed


__all__ = ["home_of", "listed_files"]
