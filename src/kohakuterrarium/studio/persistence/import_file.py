"""Bring a session file from elsewhere on disk into the session folder."""

import sqlite3
from pathlib import Path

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
    complete. Of a damaged file the readable rows are copied; one without any is
    refused.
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
    if not looks_broken(source):
        try:
            copy_database(source, target, snapshot=True)
            return name
        except sqlite3.DatabaseError as exc:
            target.unlink(missing_ok=True)
            if not is_corruption(exc):
                raise SessionImportError(
                    f"{source.name} could not be copied: {exc}"
                ) from exc
    if not salvage(source, target):
        target.unlink(missing_ok=True)
        raise SessionImportError(f"{source.name} is not a session file")
    finish_mended(target, source)
    return name
