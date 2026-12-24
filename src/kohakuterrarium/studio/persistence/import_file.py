"""Bring a session file from elsewhere on disk into the session folder."""

import sqlite3
from contextlib import ExitStack
from pathlib import Path

from kohakuterrarium.session.building import (
    building_name,
    copy_artifacts,
    discard,
    discard_abandoned,
    fold_in,
    place,
)
from kohakuterrarium.session.files import is_session_file_name
from kohakuterrarium.session.migrations.v4.copying import copy_database
from kohakuterrarium.session.repair.check import looks_broken
from kohakuterrarium.session.repair.mend import finish_mended
from kohakuterrarium.session.repair.salvage import salvage
from kohakuterrarium.session.resume.target import current_file
from kohakuterrarium.session.vault.apart.program import is_corruption
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)

SESSION_SUFFIX = ".kohakutr"


class SessionImportError(ValueError):
    """The file cannot be imported as a session."""


def _free_name(stem: str, session_dir: Path) -> str:
    name, number = stem, 1
    while (
        resolve_session_path(name, session_dir) is not None
        or (session_dir / f"{name}{SESSION_SUFFIX}").exists()
    ):
        number += 1
        name = f"{stem}-{number}"
    return name


def import_session_file(source: Path, session_dir: Path) -> str:
    """Copy ``source`` into ``session_dir`` and return the session's name.

    A file already inside ``session_dir`` is left where it is. Of a session that
    lies there in several formats the newest is taken. The copy goes through
    SQLite's backup API, so a session that still has write-ahead data arrives
    complete, and the pictures and files beside it come along. Of a damaged file the
    readable rows are copied; one without any is refused.
    """
    source = source.resolve()
    if not is_session_file_name(source.name) or not source.is_file():
        raise SessionImportError(f"{source.name} is not a {SESSION_SUFFIX} file")
    source = current_file(source)
    if source.parent == session_dir.resolve():
        return normalize_session_stem(source)

    session_dir.mkdir(parents=True, exist_ok=True)
    name = _free_name(normalize_session_stem(source), session_dir)
    target = session_dir / f"{name}{SESSION_SUFFIX}"
    discard_abandoned(target, held=False)
    building = building_name(target)
    with ExitStack() as cleanup:
        cleanup.callback(discard, building)
        _copy_whole(source, building)
        fold_in(building)
        copy_artifacts(source, target, Path(f"{building}.artifacts"))
        place(building, target)
    return name


def _copy_whole(source: Path, building: Path) -> None:
    """Copy ``source``, or what can still be read of it, to ``building``."""
    if not looks_broken(source):
        try:
            copy_database(source, building, snapshot=True)
            return
        except sqlite3.DatabaseError as exc:
            discard(building)
            if not is_corruption(exc):
                raise SessionImportError(
                    f"{source.name} could not be copied: {exc}"
                ) from exc
    if not salvage(source, building):
        raise SessionImportError(f"{source.name} is not a session file")
    finish_mended(building, source)
