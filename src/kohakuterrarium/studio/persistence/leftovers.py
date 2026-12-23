"""Files on disk that no saved session shows any more (blocking).

Pictures, videos and other files stay when a session is deleted without them. Those
from before an upgrade stay in their old folder when the older session file is gone.
"""

import mimetypes
import os
import re
import shutil
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote

from kohakuterrarium.session.machines import MIRROR_FOLDER
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import was_deleted
from kohakuterrarium.studio.persistence.artifact_use import Relations, session_files_in
from kohakuterrarium.studio.persistence.viewer.paths import (
    all_session_files,
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_FOLDER = ".artifacts"
_UPGRADED = ".kohakutr"
_PUT_ASIDE = f"*{_UPGRADED}*.damaged-*"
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
    title: str = ""
    maybe_shown: bool = False

    def describe(self) -> dict[str, Any]:
        """The row of a list: how many files, their size and age."""
        stats = [stat for path in self.files if (stat := _stat(path))]
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "title": self.title,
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
    """What is left in these session folders and in their copies of other machines."""
    found = []
    for number, session_dir in enumerate(session_dirs):
        sessions = all_session_files(session_dir)
        here = [*_in_folder(session_dir, sessions, f"{number}/")]
        mirror = session_dir / MIRROR_FOLDER
        here += _in_folder(mirror, sessions, f"{number}/{MIRROR_FOLDER}/")
        if any(one.kind == "deleted_session" for one in here):
            shown = _names_shown(sessions)
            for one in here:
                deleted = one.kind == "deleted_session"
                one.maybe_shown = deleted and (shown is None or one.name in shown)
        found += here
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
            logger.warning("left files not deleted", name=one.name, error=str(exc))
            kept.append(one.id)
    return kept


def _delete(one: Leftover) -> None:
    if one.kind == "deleted_session":
        for folder in one.folders:
            shutil.rmtree(folder)
        return
    (older,) = one.folders
    for path in one.files:
        path.unlink(missing_ok=True)
    if not any(session_files_in(older)):
        shutil.rmtree(older)


def _in_folder(folder: Path, sessions: list[Path], prefix: str) -> Iterator[Leftover]:
    present = {normalize_session_stem(p) for p in sessions if p.parent == folder}
    # A damaged file that was put aside is kept for the user, and its files with it.
    present |= {p.name.split(_UPGRADED)[0] for p in folder.glob(_PUT_ASIDE)}
    by_name: dict[str, list[Path]] = {}
    for path in sorted(folder.glob(f"*{_FOLDER}")):
        if path.is_dir() and not path.is_symlink():
            name = path.name.removesuffix(_FOLDER).removesuffix(_UPGRADED)
            by_name.setdefault(name, []).append(path)
    for name, folders in by_name.items():
        if name not in present:
            files = [path for one in folders for path in session_files_in(one)]
            yield Leftover(prefix + name, "deleted_session", name, folders, files)
        elif len(folders) > 1 and not _has_first_file(folder / name):
            older = folder / (name + _FOLDER)
            newer = folder / (name + _UPGRADED + _FOLDER)
            files = [
                path
                for path in session_files_in(older)
                if _went_on(newer, path.relative_to(older).as_posix())
            ]
            title = _title(resolve_session_path(name, folder, partial=False))
            yield Leftover(prefix + name, "before_upgrade", name, [older], files, title)


def _has_first_file(session: Path) -> bool:
    """Whether the session file is there that the files without a version belong to."""
    return any(Path(f"{session}{end}").exists() for end in (_UPGRADED, ".kt"))


def _went_on(newer: Path, name: str) -> bool:
    """Whether the newer folder has this file too, or the user deleted it there."""
    return (newer / name).is_file() or was_deleted(newer, name)


def _names_shown(sessions: list[Path]) -> set[str] | None:
    """The sessions whose files these ones may show; ``None`` when that is unknown."""
    try:
        related = [Relations(path) for path in sessions]
        present = {name for one in related for name in one.names}
        shown = {name for one in related for name in one.related}
        for path, one in zip(sessions, related, strict=True):
            # The one it was made from is gone, and with it what that one showed.
            if one.parents - present:
                shown |= _named_in(path)
    except Exception as exc:  # noqa: BLE001 - then every one may be shown
        logger.warning("unknown whose files the sessions show", error=str(exc))
        return None
    return shown


def _named_in(path: Path) -> set[str]:
    """The sessions whose files the records of the session at ``path`` name."""
    store = SessionStore.open_readonly(path)
    try:
        events = (str(event) for _key, event in store.get_all_events())
        return {unquote(name) for text in events for name in _SHOWN.findall(text)}
    finally:
        store.close(update_status=False)


def _title(path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return str(read_session_meta(path, keys=("name",)).get("name") or "")
    except Exception as exc:  # noqa: BLE001 - the row has the session's id too
        logger.info("a session has no readable title", path=str(path), error=str(exc))
        return ""


def _kind(path: Path) -> str:
    return (mimetypes.guess_type(path.name)[0] or "").split("/")[0]


def _stat(path: Path) -> os.stat_result | None:
    try:
        return path.stat()
    except OSError:
        return None


__all__ = ["Leftover", "delete_leftovers", "find_leftovers"]
