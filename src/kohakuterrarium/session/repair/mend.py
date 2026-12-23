"""Make a damaged session file usable again without losing it (blocking)."""

import os
import shutil
import sqlite3
import time
from contextlib import ExitStack, closing
from pathlib import Path
from uuid import uuid4

from kohakuvault import KVault

from kohakuterrarium.session.file_note import DAMAGED
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.files import version_in_name
from kohakuterrarium.session.migrations.v4.copying import (
    BUILDING_SUFFIX,
    copy_database,
    discard,
)
from kohakuterrarium.session.migrations.v4.migrate import convert_copy
from kohakuterrarium.session.repair.check import is_database, is_sound, looks_broken
from kohakuterrarium.session.repair.salvage import salvage
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    archive_family,
    detect_format_version,
)
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.io import copy_rows
from kohakuterrarium.session.vault.read import wal_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ASIDE = ".damaged-"
_REPLACE_TRIES = 5


def mend_if_broken(path: Path, *, thorough: bool = False) -> bool:
    """Replace the session file at ``path`` when it is damaged as a whole.

    The damaged file stays under another name. The new one has every row that can
    still be read, and what the file of an older format beside it has. ``thorough``
    has SQLite look through all of it, else only its start and length are looked at.
    A file of which nothing can be read, without an older one, stays as it is.
    """
    if not path.is_file() or not (
        looks_broken(path) or (thorough and not is_sound(path))
    ):
        return False
    if not is_database(path) and _older_file(path) is None:
        return False
    lock = acquire_writer_lock(str(path))
    try:
        return _mend(path)
    finally:
        release_writer_lock(lock)


def _mend(path: Path) -> bool:
    building = path.with_name(f".{uuid4().hex}{BUILDING_SUFFIX}")
    left = Path(f"{building}.left")
    with ExitStack() as cleanup:
        cleanup.callback(discard, building)
        cleanup.callback(discard, left)
        rows = salvage(path, left)
        from_old = _from_older_file(path, building)
        if from_old:
            _lay_over(left, building)
        elif rows:
            os.replace(left, building)
        else:
            return False
        aside = _aside_name(path)
        note_damage(building, aside, from_old=from_old)
        _swap(building, path, aside)
    logger.warning("Damaged session file replaced", path=str(path), kept=str(aside))
    return True


def _from_older_file(path: Path, building: Path) -> bool:
    """Make ``building`` from the older file of the session at ``path``, if there is one."""
    older = _older_file(path)
    if older is None:
        return False
    source, version = older
    try:
        copy_database(source, building)
        if version < FORMAT_VERSION:
            convert_copy(source, building, version)
        return True
    except Exception as exc:
        logger.warning("Older file not usable", path=str(source), error=str(exc))
        discard(building)
        return False


def _older_file(path: Path) -> tuple[Path, int] | None:
    """The sound file of the newest older format of this session, and its format."""
    found = []
    for suffix, file in archive_family(path):
        if file == path or (suffix or 0) >= version_in_name(path) or looks_broken(file):
            continue
        try:
            version = detect_format_version(file)
        except ValueError:
            continue
        if 1 < version <= FORMAT_VERSION:
            found.append((version, file))
    version, file = max(found, default=(0, None))
    return None if file is None else (file, version)


def _lay_over(rows: Path, target: Path) -> None:
    """Put the readable rows of ``rows`` in place of those of ``target``."""
    for table in TABLE_NAMES:
        source, into = KVault(str(rows), table=table), KVault(str(target), table=table)
        try:
            source.enable_auto_pack()
            into.enable_auto_pack()
            copy_rows(source, into, what=table)
        finally:
            dispose(source)
            dispose(into)


def note_damage(mended: Path, damaged: Path, *, from_old: bool = False) -> None:
    """Say in the session ``mended`` that it was put together from ``damaged``."""
    store = SessionStore(mended)
    try:
        if from_old:
            store.meta["format_version"] = FORMAT_VERSION
        add_file_note(store, DAMAGED, file=str(damaged), from_old=from_old)
        store.flush()
    finally:
        store.close(update_status=False)


def _aside_name(path: Path) -> Path:
    number = 1
    while (aside := path.with_name(f"{path.name}{ASIDE}{number}")).exists():
        number += 1
    return aside


def _swap(building: Path, path: Path, aside: Path) -> None:
    """Put ``building`` in the place of ``path``, which goes on as ``aside``.

    A session file lies at ``path`` at every moment. The damaged file's write-ahead
    data goes with it, so that it is never applied to the new one.
    """
    with closing(sqlite3.connect(building)) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    wal, kept_wal = wal_path(path), wal_path(aside)
    _keep(path, aside)
    if wal.exists():
        _keep(wal, kept_wal)
        wal.unlink()
    try:
        _replace(building, path)
    except BaseException:
        if kept_wal.exists():
            os.replace(kept_wal, wal)
        aside.unlink()
        raise


def _replace(file: Path, target: Path) -> None:
    """Replace ``target``, which a reader may be just leaving."""
    for attempt in range(1, _REPLACE_TRIES + 1):
        try:
            os.replace(file, target)
            return
        except PermissionError:
            if attempt == _REPLACE_TRIES:
                raise
            time.sleep(0.05 * attempt)


def _keep(file: Path, name: Path) -> None:
    """Give ``file`` a second name, or copy it where the disk has no links."""
    try:
        os.link(file, name)
    except OSError:
        shutil.copy2(file, name)


def damaged_files(path: Path) -> list[Path]:
    """The files put aside when the session of ``path`` was mended."""
    start = f"{path.name}{ASIDE}"
    return sorted(f for f in path.parent.iterdir() if f.name.startswith(start))
