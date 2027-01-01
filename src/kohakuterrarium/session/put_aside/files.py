"""Move the files of sessions into a folder of their own and back, all or none (blocking).

What Studio deletes goes the same way, with a shelf that tells where it came from.

A *shelf* is a folder in the session folder, and each *entry* of it one folder with
sessions that went together. Their files have the places in it that they had in the
session folder, so that by hand they come back by moving them one shelf up. A move that
was cut off is finished by :func:`settle`: everything goes where the file in use is.
"""

import errno
import os
import re
import shutil
import time
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from itertools import count
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.session.files import is_session_file_name, stem_of_name
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.file.beside import read_beside
from kohakuterrarium.utils.deleted import ABOUT, DELETED
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# In ``about.json``: where files came from that are no sessions. Only a shelf of KT's own
# may say so, see :func:`entries`.
ROOT = "root"

_LOCK = ".lock"
_GOING = ".going-"
_LABEL_LENGTH = 40
_NOT_IN_NAMES = re.compile(
    r'[<>:"/\\|?*\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]+'
)
# On Windows a file that somebody reads, or closed a moment ago, cannot be renamed.
_RENAME_ATTEMPTS = 31
_RENAME_PAUSE_S = 0.1
_LOCK_SECONDS = 20.0
_LOCK_PAUSE_S = 0.05


@dataclass(frozen=True)
class Family:
    """The files of one session, by their places in the session folder.

    ``current`` is the file in use, ``older`` those of earlier formats with what lies
    beside them, and ``beside`` everything else.
    """

    name: str
    current: str
    older: tuple[str, ...] = ()
    beside: tuple[str, ...] = ()

    @classmethod
    def of(
        cls,
        root: Path,
        name: str,
        current: Path,
        older: Iterable[Path] = (),
        beside: Iterable[Path] = (),
    ) -> "Family":
        """The family of files that lie below ``root``."""

        def places(paths: Iterable[Path]) -> tuple[str, ...]:
            return tuple(
                dict.fromkeys(one.relative_to(root).as_posix() for one in paths)
            )

        (in_use,) = places([current])
        return cls(name, in_use, places(older), places(beside))


@dataclass(frozen=True)
class Entry:
    """One folder of a shelf, and what its ``about.json`` says."""

    folder: Path
    about: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.about["id"])

    @property
    def root(self) -> Path:
        """The folder that the files came from: that of the sessions, unless told."""
        told = self.about.get(ROOT)
        return Path(told) if told else self.folder.parent.parent

    @property
    def is_whole(self) -> bool:
        """Whether no move of it was cut off."""
        return bool(self.about.get("whole"))

    @property
    def families(self) -> list[Family]:
        return [
            Family(
                one["name"], one["current"], tuple(one["older"]), tuple(one["beside"])
            )
            for one in self.about["sessions"]
        ]

    @property
    def names(self) -> list[str]:
        return [one["name"] for one in self.about["sessions"]]

    def session_files(self) -> list[Path]:
        """The session files that are here, of every format."""
        places = (
            place
            for one in self.families
            for place in (one.current, *one.older)
            if is_session_file_name(PurePosixPath(place).name)
        )
        return [path for place in places if (path := self.folder / place).exists()]

    def came_from(self, place: str) -> Path:
        """Where the file at ``place`` lay."""
        return self.root / place


def put(
    shelf: Path, label: str, sessions: Sequence[Family], about: dict[str, Any]
) -> Entry:
    """Move the files of ``sessions`` into a new entry of ``shelf``.

    Raises ``OSError`` when one of them is held; then all are where they were.
    """
    shelf.mkdir(parents=True, exist_ok=True)
    with _alone(shelf):
        entry = _new_entry(shelf, label, sessions, about)
        try:
            for one in sessions:
                for place in (*one.older, one.current, *one.beside):
                    _move(entry.root / place, entry.folder / place)
        except OSError:
            with suppress(OSError):
                _send_back(entry)
            raise
        return _noted_if_room(entry)


def bring_back(entry: Entry) -> dict[str, Path]:
    """Move the files of ``entry`` to where they were; the file in use of each session.

    A session whose name is taken by then gets a new one. Raises ``OSError`` when a file
    is held, then all stay here, and ``NotFoundError`` when nothing is here any more.
    """
    with _alone(entry.folder.parent):
        found = _read(entry.folder, ROOT in entry.about)
        if found is None or (entry := _settled(found)) is None:
            raise NotFoundError("This conversation is not among the deleted ones")
        names = _free_names(entry)
        try:
            entry = _noted(entry, whole=False, names=names)
        except OSError:
            # A full disk takes no note, and gets its files back all the same: only a new
            # name would be lost with a move that is cut off.
            if names:
                raise
        try:
            for one in entry.families:
                for place in (*one.beside, one.current, *one.older):
                    _move(entry.folder / place, _target(entry, one, place))
        except OSError:
            with suppress(OSError):
                _take_in(entry)
                _noted(entry, whole=True, names={})
            raise
        back = {one.name: _target(entry, one, one.current) for one in entry.families}
        _remove(entry.folder)
        return back


def drop(entry: Entry) -> None:
    """Delete the files of ``entry`` for good. Raises ``OSError`` when they are held."""
    with _alone(entry.folder.parent):
        if entry.folder.exists():
            _remove(entry.folder)


def entries(shelf: Path, *, rooted: bool = False) -> list[Entry]:
    """What lies in ``shelf``, the oldest first; a move that was cut off is finished.

    ``rooted`` is a shelf whose entries tell their :data:`ROOT`; any other has none of these.
    """
    found = [one for folder in _folders(shelf) if (one := _read(folder, rooted))]
    if any(_is_cut(one) for one in found):
        with _alone(shelf):
            found = [
                one
                for folder in _folders(shelf)
                if (read := _read(folder, rooted)) and (one := _settled(read))
            ]
    return sorted(found, key=lambda one: one.about.get("at") or 0)


def clear_going(shelf: Path) -> None:
    """Remove what is left of entries whose deletion was cut off."""
    for folder in shelf.glob(f"{_GOING}*") if shelf.is_dir() else ():
        shutil.rmtree(folder, ignore_errors=True)


def session_files_in(shelf: Path) -> list[Path]:
    """The session files of every format that lie in ``shelf``."""
    found = (one for folder in _folders(shelf) if (one := _read(folder)))
    return [path for one in found for path in one.session_files()]


def label_of(at: float, title: str) -> str:
    """The name of an entry in a file manager: when it was put there, and what it is."""
    moment = time.strftime("%Y-%m-%d %H.%M", time.localtime(at))
    words = " ".join(_NOT_IN_NAMES.sub(" ", title).split())
    return f"{moment} {words[:_LABEL_LENGTH]}".rstrip(" .")


def _new_entry(
    shelf: Path, label: str, sessions: Sequence[Family], about: dict[str, Any]
) -> Entry:
    for number in count(1):
        folder = shelf / (label if number == 1 else f"{label} ({number})")
        try:
            folder.mkdir()
            break
        except FileExistsError:
            continue
    rows = [
        {
            "name": one.name,
            "current": one.current,
            "older": list(one.older),
            "beside": list(one.beside),
        }
        for one in sessions
    ]
    made = {"id": uuid4().hex[:16], "at": time.time(), **about, "sessions": rows}
    try:
        return _noted(Entry(folder, made), whole=False)
    except OSError:
        # Nothing was moved yet.
        shutil.rmtree(folder, ignore_errors=True)
        raise


def _noted(entry: Entry, *, whole: bool, names: dict[str, str] | None = None) -> Entry:
    """``entry`` with a new state, which is on the disk before any file moves."""
    about = {**entry.about, "whole": whole}
    if names is not None:
        about["back_as"] = names
    write_json(entry.folder / ABOUT, about)
    return Entry(entry.folder, about)


def _noted_if_room(entry: Entry) -> Entry:
    """``entry``, all of which is here; a full disk leaves that to who reads it next."""
    try:
        return _noted(entry, whole=True, names={})
    except OSError as error:
        logger.warning("Not noted as whole", path=str(entry.folder), error=str(error))
        return Entry(entry.folder, {**entry.about, "whole": True, "back_as": {}})


def _folders(shelf: Path) -> list[Path]:
    try:
        with os.scandir(shelf) as found:
            return [
                shelf / one.name
                for one in found
                if not one.name.startswith(".") and one.is_dir(follow_symlinks=False)
            ]
    except FileNotFoundError:
        return []


def _read(folder: Path, rooted: bool = False) -> Entry | None:
    """The entry in ``folder``; None for a folder that is none."""
    if (about := read_json(folder / ABOUT)) is None:
        return None
    if isinstance(about, dict) and (ROOT in about) is not rooted:
        return None
    try:
        entry = Entry(folder, about)
        places = [
            place
            for one in entry.families
            for place in (one.current, *one.older, *one.beside)
        ]
        if entry.id and all(map(_is_inside, places)):
            return entry
    except (AttributeError, KeyError, TypeError) as error:
        logger.warning(
            "Not read what was put aside", path=str(folder), error=str(error)
        )
        return None
    logger.warning("Files put aside name another place", path=str(folder))
    return None


def _is_inside(place: str) -> bool:
    path = PurePosixPath(place)
    odd = "\\" in place or ":" in place
    return bool(path.parts) and not (path.is_absolute() or ".." in path.parts or odd)


def _is_cut(entry: Entry) -> bool:
    """Whether a move ended in the middle, or somebody moved the file in use by hand."""
    return not entry.is_whole or not all(
        os.path.lexists(entry.folder / one.current) for one in entry.families
    )


def _settled(entry: Entry) -> Entry | None:
    """``entry`` once each session is in one place; None when nothing of it is here."""
    if not _is_cut(entry):
        return entry
    for one in entry.families:
        here = os.path.lexists(entry.folder / one.current)
        there = os.path.lexists(_target(entry, one, one.current))
        try:
            if there and not (here and entry.is_whole):
                _send_back(entry, [one], tidy=False)
            elif here and not entry.is_whole:
                _take_in(entry, [one])
        except OSError as error:
            logger.warning(
                "A move of a session is not finished yet",
                session=one.name,
                error=str(error),
            )
            return entry
    rows = entry.about["sessions"]
    left = [one for one in rows if os.path.lexists(entry.folder / one["current"])]
    if left:
        kept = Entry(entry.folder, {**entry.about, "sessions": left})
        return _noted_if_room(kept)
    if not _holds_files(entry.folder):
        _remove(entry.folder)
    return None


def _send_back(
    entry: Entry, families: Iterable[Family] | None = None, *, tidy: bool = True
) -> None:
    """Move what is here of ``families`` to the session folder, over nothing there."""
    for one in entry.families if families is None else families:
        for place in (*one.beside, one.current, *one.older):
            source, target = entry.folder / place, _target(entry, one, place)
            if os.path.lexists(source) and not os.path.lexists(target):
                _move(source, target)
    if tidy and not _holds_files(entry.folder):
        _remove(entry.folder)


def _take_in(entry: Entry, families: Iterable[Family] | None = None) -> None:
    """Move what is in the session folder of ``families`` here, over nothing here."""
    for one in entry.families if families is None else families:
        for place in (*one.older, one.current, *one.beside):
            source, target = _target(entry, one, place), entry.folder / place
            if os.path.lexists(source) and not os.path.lexists(target):
                _move(source, target)


def _target(entry: Entry, one: Family, place: str) -> Path:
    """Where ``place`` of a session is, or comes back to, in the session folder."""
    name = (entry.about.get("back_as") or {}).get(one.name, one.name)
    path = PurePosixPath(place)
    if name != one.name and path.name.startswith(one.name):
        path = path.with_name(name + path.name[len(one.name) :])
    return entry.root / path


def _free_names(entry: Entry) -> dict[str, str]:
    """The new names of those sessions whose own is in use again."""
    names: dict[str, str] = {}
    folders = (entry.root, entry.root / MIRROR_FOLDER)
    if ROOT in entry.about:
        folders = ()
    for one in entry.families:
        for number in count(1):
            name = one.name if number == 1 else f"{one.name}-{number}"
            as_named = Entry(entry.folder, {**entry.about, "back_as": {one.name: name}})
            places = (one.current, *one.older, *one.beside)
            in_use = name in names.values() or _is_named_in(folders, name)
            if not in_use and not any(
                os.path.lexists(_target(as_named, one, place))
                for place in places
                if os.path.lexists(entry.folder / place)
            ):
                break
        if name != one.name:
            names[one.name] = name
    return names


def _is_named_in(folders: Iterable[Path], name: str) -> bool:
    """Whether a session file in one of ``folders`` is that of a session ``name``."""
    wanted = name.casefold()
    for folder in folders:
        with suppress(FileNotFoundError), os.scandir(folder) as found:
            for one in found:
                if not one.name.casefold().startswith(wanted):
                    continue
                if (
                    is_session_file_name(one.name)
                    and stem_of_name(one.name).casefold() == wanted
                ):
                    return True
    return False


def _move(source: Path, target: Path) -> None:
    """Rename a file or folder, waiting a while for who still reads it; what is not
    there is left out."""
    if not os.path.lexists(source):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(_RENAME_ATTEMPTS):
        try:
            source.rename(target)
            return
        except OSError as error:
            if error.errno == errno.EXDEV:
                _move_to_disk(source, target)
                return
            if attempt == _RENAME_ATTEMPTS - 1:
                raise
            time.sleep(_RENAME_PAUSE_S)


def _move_to_disk(source: Path, target: Path) -> None:
    """:func:`_move` where a folder of the session folder leads to another disk."""
    copy = target.with_name(f"{target.name}.{uuid4().hex[:8]}.part")
    try:
        if source.is_dir():
            shutil.copytree(source, copy, symlinks=True)
        else:
            # A plain handle on it would take the locks of who still reads it away.
            with copy.open("xb") as file:
                file.writelines(read_beside(source))
            shutil.copystat(source, copy)
        copy.rename(target)
    except OSError:
        shutil.rmtree(copy, ignore_errors=True)
        if copy.is_file():
            copy.unlink()
        raise
    if source.is_dir():
        shutil.rmtree(source, ignore_errors=True)
    else:
        source.unlink(missing_ok=True)


def _holds_files(folder: Path) -> bool:
    return any(
        name != ABOUT or Path(place) != folder
        for place, _folders, names in os.walk(folder)
        for name in names
    )


def _remove(folder: Path) -> None:
    """Delete an entry: it is gone at once by its name, whatever stays of it a while."""
    going = folder.with_name(f"{_GOING}{uuid4().hex}")
    _move(folder, going)
    shutil.rmtree(going, ignore_errors=True)


@contextmanager
def _alone(shelf: Path) -> Iterator[None]:
    """Have no other thread or program move anything of ``shelf`` meanwhile."""
    lock = FileLock(shelf / _LOCK, brief=True)
    until = time.monotonic() + _LOCK_SECONDS
    while True:
        try:
            lock.acquire()
            break
        except FileLockBusy as error:
            if time.monotonic() > until:
                raise ConflictError(
                    "Another KohakuTerrarium moves deleted conversations just now"
                ) from error
            time.sleep(_LOCK_PAUSE_S)
    try:
        yield
    finally:
        lock.release()


__all__ = [
    "ABOUT",
    "DELETED",
    "ROOT",
    "Entry",
    "Family",
    "bring_back",
    "clear_going",
    "drop",
    "entries",
    "label_of",
    "put",
    "session_files_in",
]
