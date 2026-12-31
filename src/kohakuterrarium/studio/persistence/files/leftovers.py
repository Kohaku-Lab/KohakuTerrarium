"""Files on disk that no saved session shows any more (blocking).

Pictures, videos and other files stay when a session is deleted without them. Those
from before an upgrade stay in their old folder when the older session file is gone.
"""

import os
import re
import shutil
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote

from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.put_aside.files import DELETED, entries
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.persistence.artifacts.use import (
    files_gone_on,
    remove_gone_on,
    session_files_in,
)
from kohakuterrarium.studio.persistence.files.known_as import creature_in, known_as
from kohakuterrarium.studio.persistence.session_index.relations import relations_in
from kohakuterrarium.studio.persistence.viewer.paths import resolve_session_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.media_types import media_type

logger = get_logger(__name__)

_FOLDER = ".artifacts"
_UPGRADED = ".kohakutr"
_VERSIONED = re.compile(r"\.kohakutr[.-]v([0-9]+)", re.IGNORECASE)
_ENDING = re.compile(r"\.(?:kohakutr|kt)(?:\Z|[.-])", re.IGNORECASE)
_SESSION_FILE = re.compile(
    r"(.+)(\.(?:kohakutr|kt)(?:[.-]v[0-9]+)?(?:\.damaged-.+)?)", re.IGNORECASE
)
_SAMPLES = 4
_SHOWN = re.compile(r"/api/sessions/([^/\s\"']+)/artifacts/")

Kind = Literal["deleted_session", "before_upgrade"]


@dataclass
class Leftover:
    """What is left of one session: ``files`` in ``folders``, and nothing shows them.

    ``maybe_shown`` says that another saved session may still show some.
    """

    id: str
    kind: Kind
    name: str
    folders: list[Path]
    files: list[Path] = field(default_factory=list)
    called: dict[str, str] = field(default_factory=dict)
    maybe_shown: bool = False

    def describe(self) -> dict[str, Any]:
        """The row of a list: how many files, their size and age."""
        stats = [stat for path in self.files if (stat := _stat(path))]
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "title": "",
            "creature": creature_in(self.name),
            **self.called,
            "files": len(self.files),
            "bytes": sum(stat.st_size for stat in stats),
            "last_changed": max((stat.st_mtime for stat in stats), default=None),
            "maybe_shown": self.maybe_shown,
            "samples": self._samples(),
        }

    def _samples(self) -> list[dict[str, str]]:
        """The newest pictures, as the names to ask for them with."""
        found = [
            {
                "session": folder.name.removesuffix(_FOLDER),
                "artifact": path.relative_to(folder).as_posix(),
                "at": stat.st_mtime,
            }
            for folder in self.folders
            for path in self.files
            if path.is_relative_to(folder) and _kind(path) == "image"
            if (stat := _stat(path))
        ]
        newest = sorted(found, key=lambda one: one.pop("at"), reverse=True)
        return newest[:_SAMPLES]


def find_leftovers(session_dirs: Collection[Path]) -> list[Leftover]:
    """What is left in these session folders and in their copies of other machines.

    Not that of a deleted session that can still come back.
    """
    found = []
    for number, session_dir in enumerate(session_dirs):
        waiting = {name for one in entries(session_dir / DELETED) for name in one.names}
        here = [*_in_folder(session_dir, f"{number}/")]
        mirror = session_dir / MIRROR_FOLDER
        here += _in_folder(mirror, f"{number}/{MIRROR_FOLDER}/")
        if any(one.kind == "deleted_session" for one in here):
            shown = _names_shown(session_dir)
            for one in here:
                deleted = one.kind == "deleted_session"
                one.maybe_shown = deleted and (shown is None or one.name in shown)
        found += (one for one in here if one.name not in waiting)
    return [one for one in found if one.files]


def delete_leftovers(session_dirs: Collection[Path], ids: Collection[str]) -> list[str]:
    """Delete these of what :func:`find_leftovers` finds now; returns those that stay."""
    kept = []
    for one in find_leftovers(session_dirs):
        if one.id not in ids:
            continue
        try:
            _delete(one)
        except OSError as exc:
            logger.warning("left files not deleted", session=one.name, error=str(exc))
            kept.append(one.id)
    return kept


def _delete(one: Leftover) -> None:
    if one.kind == "deleted_session":
        for folder in one.folders:
            shutil.rmtree(folder)
        return
    (older,) = one.folders
    remove_gone_on(older, one.files)


def _in_folder(folder: Path, prefix: str) -> Iterator[Leftover]:
    by_name: dict[str, list[Path]] = {}
    for path in sorted(folder.glob(f"*{_FOLDER}")):
        name = path.name.removesuffix(_FOLDER).removesuffix(_UPGRADED)
        # A copy in progress has a hidden name, or one with more after the ending.
        if name.startswith(".") or _ENDING.search(name):
            continue
        if path.is_dir() and not path.is_symlink():
            by_name.setdefault(name, []).append(path)
    # Read after the folders, so that a session that starts meanwhile is seen.
    files_of = _session_files(folder)
    for name, folders in by_name.items():
        older = folder / f"{name}{_FOLDER}"
        newer = folder / f"{name}{_UPGRADED}{_FOLDER}"
        endings = files_of.get(name.casefold())
        if not endings:
            files = [path for one in folders for path in session_files_in(one)]
            yield Leftover(prefix + name, "deleted_session", name, folders, files)
        elif len(folders) > 1 and _went_on_in_newer(endings):
            files = files_gone_on(older, newer)
            path = resolve_session_path(name, folder, partial=False)
            called = known_as(path) if path is not None else {}
            yield Leftover(
                prefix + name, "before_upgrade", name, [older], files, called
            )


def _session_files(folder: Path) -> dict[str, list[str]]:
    """What follows the name of each session, in small letters, in the names of its files.

    That are the files of every format, a later one too, and those put aside as damaged.
    """
    found: dict[str, list[str]] = {}
    for path in folder.iterdir() if folder.is_dir() else ():
        if (match := _SESSION_FILE.fullmatch(path.name)) and path.is_file():
            found.setdefault(match[1].casefold(), []).append(match[2])
    return found


def _went_on_in_newer(endings: list[str]) -> bool:
    """Whether a session is only in files that are known to have the newer folder."""
    found = [_VERSIONED.fullmatch(one) for one in endings]
    return all(one and int(one[1]) <= FORMAT_VERSION for one in found)


def _names_shown(session_dir: Path) -> set[str] | None:
    """The sessions whose files those of the folder may show; ``None`` when unknown."""
    try:
        sessions = relations_in(session_dir)
        present = {name for one in sessions.values() for name in one.names}
        shown = {name for one in sessions.values() for name in one.related}
        for path, one in sessions.items():
            # The one it was made from is gone, and with it what that one showed.
            if one.parents - present:
                shown |= _named_in(path)
    except Exception as exc:  # noqa: BLE001 - then every one may be shown
        logger.warning("unknown whose files the sessions show", error=str(exc))
        return None
    return shown


def _named_in(path: Path) -> set[str]:
    """The sessions whose files the records of the session at ``path`` name."""
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        events = (str(event) for _key, event in store.get_all_events())
        return {unquote(name) for text in events for name in _SHOWN.findall(text)}
    finally:
        store.close(update_status=False)


def _kind(path: Path) -> str:
    return media_type(path.name, "").split("/")[0]


def _stat(path: Path) -> os.stat_result | None:
    try:
        return path.stat()
    except OSError:
        return None


__all__ = ["Leftover", "delete_leftovers", "find_leftovers"]
