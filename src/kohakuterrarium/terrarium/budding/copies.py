"""The copies of all buds: who works in them, and which nobody needs (requires blocking)."""

import os
import threading
import time
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.session.files import lasting_path, newest_sessions
from kohakuterrarium.session.put_aside.files import DELETED, session_files_in
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY, has_gone_on
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.session.vault.read import open_read_table
from kohakuterrarium.terrarium.budding.folder import (
    GOING,
    OwnFolder,
    birth_of,
    clear_going,
    guessed,
    tidy,
)
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PLACE = "buds"
_DESCENT = ":bud"
# A bud that is just being made is in no saved session yet.
_NEW_S = 24 * 3600
_BEFORE_SWEEP_S, _BETWEEN_S = 60.0, 1.0
_swept: set[str] = set()


@dataclass(frozen=True)
class Copy:
    """A copy below a place of buds.

    ``session`` is the file of the saved session in which a creature works in it.
    Without ``is_known`` nobody has said what stood in it at its birth.
    """

    own: OwnFolder
    is_known: bool
    made: float
    session: Path | None

    @property
    def root(self) -> Path:
        return Path(self.own.root)


def root_in(place: Path, folder: str | Path) -> Path | None:
    """The copy below ``place`` that ``folder`` is in; None when it is in none."""
    try:
        parts = Path(os.path.normpath(folder)).relative_to(place).parts
    except ValueError:
        return None
    return place.joinpath(*parts[:2]) if len(parts) > 1 else None


def is_inside(folder: str | Path, root: str | Path) -> bool:
    """Whether ``folder`` is ``root`` or in it."""
    return f"{_key(folder)}{os.sep}".startswith(f"{_key(root)}{os.sep}")


def _key(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(path))


def worked_in(
    folders: Iterable[Path], without: Collection[str] = ()
) -> dict[str, Path]:
    """The folders of buds that creatures of saved sessions work in, with the session file.

    ``folders`` hold the sessions; those ``without`` are left out, by their lasting path.
    """
    found: dict[str, Path] = {}
    for path in _sessions_in(folders):
        if lasting_path(path) in without:
            continue
        named, successor = _folders_of(str(path), _stamp(path))
        # A session that was split or merged still names all who were in it.
        if named and not has_gone_on(successor, path.parent):
            found |= dict.fromkeys(named, path)
    return found


def _sessions_in(folders: Iterable[Path]) -> list[Path]:
    """The saved sessions of ``folders``, and the deleted ones that can still come back."""
    found: list[Path] = []
    for folder in dict.fromkeys(map(real_path, folders)):
        try:
            found += newest_sessions(folder)
            found += session_files_in(folder / DELETED)
        except OSError as exc:
            logger.debug("No sessions read", folder=str(folder), error=str(exc))
    return found


def _stamp(path: Path) -> tuple[int, ...]:
    found = []
    for name in (path, f"{path}-wal"):
        try:
            stat = os.stat(name)
        except OSError:
            continue
        found += [stat.st_mtime_ns, stat.st_size]
    return tuple(found)


@lru_cache(maxsize=4096)
def _folders_of(path: str, _stamp: tuple[int, ...]) -> tuple[tuple[str, ...], Any]:
    """The folders of buds that the session at ``path`` names, and its successor marker."""
    try:
        meta = read_session_meta(Path(path), keys=(MANIFEST_KEY, "pwd", SUCCESSOR_KEY))
    except Exception as exc:  # noqa: BLE001 - one session does not hide the others
        logger.info("Folders of a session not read", path=path, error=str(exc))
        return (), None
    manifest = meta.get(MANIFEST_KEY)
    rows = manifest.get("creatures") if isinstance(manifest, Mapping) else None
    named = [meta.get("pwd"), *(one.get("pwd") for one in rows or ())]
    folders = tuple(
        str(real_path(one))
        for one in named
        if isinstance(one, str) and PLACE in Path(one).parts
    )
    return folders, meta.get(SUCCESSOR_KEY)


def _really_at(own: OwnFolder) -> OwnFolder:
    return own.placed_at(real_path(own.root))


def births_in(session: Path) -> list[OwnFolder]:
    """The copies that the buds of a saved session were given, those that left as well."""
    try:
        table = open_read_table(session, "state", snapshot=True)
        if table is None:
            return []
        try:
            keys = [k for k in scan_keys(table) if key_text(k).endswith(_DESCENT)]
            rows = [table.get(key) for key in keys]
        finally:
            dispose(table)
        owns = [row.get("own") for row in rows if isinstance(row, dict)]
        return [_really_at(OwnFolder(**own)) for own in owns if isinstance(own, dict)]
    except Exception as exc:  # noqa: BLE001 - one session does not hide the others
        logger.info("Buds of a session not read", path=str(session), error=str(exc))
        return []


def _user_of(root: Path, used: Mapping[str, Path]) -> Path | None:
    return next((path for one, path in used.items() if is_inside(one, root)), None)


def copies_in(place: Path, sessions: Iterable[Path]) -> list[Copy]:
    """Every copy below ``place``; ``sessions`` are the folders of saved sessions."""
    place = real_path(place)
    roots = [root for one in _folders_in(place) for root in _folders_in(one)]
    if not roots:
        return []
    born = {root: birth_of(root) for root in roots}
    beside = (Path(one[1]).parent for one in born.values() if one and one[1])
    folders = list(dict.fromkeys([*sessions, *beside]))
    said: dict[str, OwnFolder] = {}
    if not all(born.values()):
        for path in _sessions_in(folders):
            said |= {_key(own.root): own for own in births_in(path)}
    used, found = worked_in(folders), []
    for root, birth in born.items():
        own = birth[0] if birth else said.get(_key(root))
        try:
            made = (root / ".git").stat().st_mtime
        except OSError:
            made = 0.0
        is_known = own is not None
        found.append(Copy(own or guessed(root), is_known, made, _user_of(root, used)))
    return found


def _folders_in(folder: Path) -> list[Path]:
    try:
        with os.scandir(folder) as entries:
            return [
                folder / one.name
                for one in entries
                if one.name != GOING and one.is_dir(follow_symlinks=False)
            ]
    except OSError:
        return []


def sweep(place: Path, sessions: Iterable[Path], pause: float = _BETWEEN_S) -> int:
    """Tidy the copies below ``place`` that no saved session needs; how many are gone.

    Those made within a day stay, and those of whose birth nothing is known. One KT
    does so at a time.
    """
    sessions = list(sessions)
    try:
        with FileLock(place / ".sweeping.lock"):
            clear_going(place)
            old = [
                one
                for one in copies_in(place, sessions)
                if one.session is None and one.is_known and one.made < _long_ago()
            ]
            gone = 0
            for one in old:
                time.sleep(pause)
                # The user may have gone on with a session meanwhile.
                if _user_of(one.root, worked_in(sessions)) is None:
                    gone += tidy(one.own)
    except (FileLockBusy, KTError, OSError) as exc:
        logger.debug("Copies of buds not looked at", place=str(place), error=str(exc))
        return 0
    if old:
        logger.info(
            "Copies of projects that buds left behind",
            place=str(place),
            deleted=gone,
            kept=len(old) - gone,
        )
    return gone


def _long_ago() -> float:
    return time.time() - _NEW_S


def sweep_soon(place: Path, sessions: Iterable[Path]) -> None:
    """:func:`sweep` in the background a while from now, once in the life of a process."""
    if (key := _key(place)) in _swept or not place.is_dir():
        return
    _swept.add(key)
    folders = list(sessions)

    def later() -> None:
        time.sleep(_BEFORE_SWEEP_S)
        sweep(place, folders)

    threading.Thread(target=later, name="kt-bud-sweep", daemon=True).start()


def tidy_left(births: Iterable[OwnFolder], sessions: Iterable[Path]) -> None:
    """Tidy those of these copies that no saved session needs any more, in the background.

    They are the ones of a session that was just deleted. A session file from elsewhere
    may name any folder: only those of this KT count.
    """
    home = real_path(config_dir())
    births = [
        one
        for one in births
        if (root := Path(one.root)).is_relative_to(home)
        and root.parent.parent.name == PLACE
    ]
    folders = list(sessions)
    if not births:
        return

    def look() -> None:
        for said in births:
            root = Path(said.root)
            if not root.exists():
                continue
            born = birth_of(root)
            beside = [Path(born[1]).parent] if born and born[1] else []
            if _user_of(root, worked_in([*folders, *beside])) is None:
                own = born[0] if born else said
                is_gone = tidy(own)
                logger.info(
                    "The session of a bud was deleted",
                    folder=own.root,
                    branch=own.branch,
                    copy="deleted" if is_gone else "kept",
                )

    threading.Thread(target=look, name="kt-bud-copies", daemon=True).start()


__all__ = [
    "PLACE",
    "Copy",
    "births_in",
    "copies_in",
    "is_inside",
    "root_in",
    "sweep",
    "sweep_soon",
    "tidy_left",
    "worked_in",
]
