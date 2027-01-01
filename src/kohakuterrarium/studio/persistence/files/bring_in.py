"""Bring a session file from elsewhere on disk into the session folder."""

import re
import sqlite3
from contextlib import ExitStack, closing
from pathlib import Path
from zipfile import BadZipFile, ZipFile, is_zipfile

from kohakuterrarium.llm.media.stored import artifacts_folder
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
from kohakuterrarium.session.own.seals import forget, look_first
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.repair.check import looks_broken
from kohakuterrarium.session.repair.mend import finish_mended
from kohakuterrarium.session.repair.salvage import read_into_own_tables, salvage
from kohakuterrarium.session.store.lifecycle.tables import TABLES_SQL
from kohakuterrarium.session.store.records.allowed import forget_allowed
from kohakuterrarium.session.store.records.guests import GUESTS
from kohakuterrarium.session.store.records.state_rows import EMBEDDING_KEY
from kohakuterrarium.session.vault.apart.process import connect_private
from kohakuterrarium.session.vault.apart.program import is_corruption, made_by
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.utils.file.atomic import move_to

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

    look_first()
    session_dir.mkdir(parents=True, exist_ok=True)
    name = _free_name(normalize_session_stem(source), session_dir)
    target = session_dir / f"{name}{SESSION_SUFFIX}"
    discard_abandoned(target, held=False)
    building = building_name(target)
    with ExitStack() as cleanup:
        cleanup.callback(discard, building)
        _copy_whole(source, building)
        _leave_behind(building)
        fold_in(building)
        copy_artifacts(source, target, Path(f"{building}.artifacts"))
        place(building, target)
    forget(target)
    return name


def import_upload(upload: Path, name: str, session_dir: Path) -> str:
    """Take a session that arrived as the file ``upload`` into ``session_dir``.

    It is a session file, or the zip archive that :func:`whole_file` makes of one with
    its pictures. ``name`` is what the file was called. The files of an archive are
    unpacked beside ``upload``, whose folder must be its own.
    """
    if not is_zipfile(upload):
        source = upload.with_name(f"{_plain(name)}{SESSION_SUFFIX}")
        move_to(upload, source)
        return import_session_file(source, session_dir)
    try:
        with ZipFile(upload) as archive:
            source = _unpack(archive, upload.parent / "unpacked")
    except (BadZipFile, NotImplementedError, OSError, RuntimeError) as exc:
        raise SessionImportError(f"{name} could not be read: {exc}") from exc
    if source is None:
        raise SessionImportError(f"{name} has no session in it")
    return import_session_file(source, session_dir)


def _plain(name: str) -> str:
    """``name`` without its endings, in letters that every address takes as they are."""
    stem = re.split(r"\.kohakutr|\.kt\b", name, maxsplit=1)[0]
    return re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-")[:60] or "session"


def _unpack(archive: ZipFile, folder: Path) -> Path | None:
    """The session file of ``archive`` in ``folder``, with what belongs to it beside it."""
    names = [name for name in archive.namelist() if "/" not in name.replace("\\", "/")]
    session = next((name for name in names if is_session_file_name(name)), None)
    if session is None:
        return None
    source = folder / session
    beside = f"{artifacts_folder(source).name}/"
    for entry in archive.infolist():
        name = entry.filename
        belongs = name in (session, f"{session}-wal") or name.startswith(beside)
        if belongs and not entry.is_dir():
            # ``extract`` keeps every name inside the folder.
            archive.extract(entry, folder)
    return source


def _leave_behind(building: Path) -> None:
    """Forget what belongs to the place the session came from.

    That is the model, address and key it was searched with, the agents outside
    KT that have a place in the original, and what its user allowed.
    """
    with closing(connect_private(building)) as db, db:
        forget_allowed(building, db)
        for table, key in (("state", EMBEDDING_KEY), ("meta", GUESTS)):
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name = ?", (table,)
            ).fetchone():
                db.execute(f"DELETE FROM {table} WHERE key = ?", (key.encode(),))


def _copy_whole(source: Path, building: Path) -> None:
    """Copy ``source``, or what can still be read of it, to ``building``, which has the
    tables that KT makes."""
    if not looks_broken(source):
        try:
            copy_database(source, building, snapshot=True)
            with closing(connect_private(building)) as db:
                is_own = made_by(db, TABLES_SQL)
            if not is_own:
                came = Path(f"{building}.came")
                building.rename(came)
                try:
                    read_into_own_tables(came, building)
                finally:
                    discard(came)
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
