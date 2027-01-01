"""Make a damaged session file usable again without losing it (blocking)."""

import os
import sqlite3
import time
from collections.abc import Mapping
from contextlib import ExitStack
from pathlib import Path

from kohakuterrarium.core.conversation.file_note import DAMAGED
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.building import (
    building_name,
    discard,
    discard_abandoned,
    fold_in,
    is_being_built,
    place,
)
from kohakuterrarium.session.drives.migration_lock import (
    drive_migration_guard,
    drive_sidecar_path,
)
from kohakuterrarium.session.drives.schema import DRIVE_SCHEMA
from kohakuterrarium.session.files import version_in_name
from kohakuterrarium.session.migrations.v4.copying import copy_database
from kohakuterrarium.session.migrations.v4.migrate import convert_copy
from kohakuterrarium.session.occupancy.registry import live_store_for, replacing
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.check import (
    has_tables_of_others,
    is_corruption,
    is_damaged,
    is_database,
    is_sound,
    is_whole_by,
    looks_broken,
)
from kohakuterrarium.session.repair.log import write_missing_turns
from kohakuterrarium.session.repair.mark import (
    SOURCE_KEY,
    FileMark,
    file_mark,
    taken_events,
)
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.repair.salvage import read_into_own_tables, salvage
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.digests.store import is_digest_key
from kohakuterrarium.session.store.events.seq_index import event_seq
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
from kohakuterrarium.session.store.records.conversation.snapshot import (
    forget_conversation,
)
from kohakuterrarium.session.vault.apart.process import run_apart
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.io import copy_rows, key_text, scan_keys
from kohakuterrarium.session.vault.library import open_table
from kohakuterrarium.session.vault.read import wal_path
from kohakuterrarium.session.vault.whole import require_whole
from kohakuterrarium.utils.file.atomic import remove_file, replace_file
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.file.names import names_starting
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ASIDE = ".damaged-"
# How many seconds a repair by another program is waited for, and its first file.
_MEND_WAIT = 60.0
_MEND_START = 1.0
_PAUSE = 0.05


def mend_if_broken(path: Path, *, thorough: bool = False) -> bool:
    """Replace the session file at ``path`` when it is damaged; whether it was.

    The damaged file stays under another name. The new one has every row that can
    still be read, and what the file of an older format beside it has. ``thorough``
    has SQLite look through all of a file that is not in use here, else only its start
    and length are looked at. Only what :func:`is_damaged` says is replaced; a
    file of which nothing can be read, without an older one, stays as it is, and so
    does one that a store of this process has open; none opens it meanwhile.

    One that is whole but has other tables than KT makes is replaced in the same way,
    without a line about it, and so are the Drives beside it.
    """
    replaced = _mend_if_broken(path, thorough)
    if thorough and replaced:
        # An older file that took the place of a damaged one is looked at as well.
        _mend_if_broken(path, thorough)
    if thorough and live_store_for(path) is None:
        own_drives(path)
    return replaced


def own_drives(path: Path) -> None:
    """Read the Drives beside the session at ``path`` into the tables of KT, unless they are
    in these."""
    drives = Path(drive_sidecar_path(path))
    if not drives.is_file() or is_whole_by(drives, DRIVE_SCHEMA):
        return
    lock = acquire_writer_lock(str(path))
    try:
        with drive_migration_guard(path), ExitStack() as cleanup:
            if is_whole_by(drives, DRIVE_SCHEMA):
                return
            building = building_name(drives)
            cleanup.callback(discard, building)
            read_into_own_tables(drives, building, DRIVE_SCHEMA)
            run_apart("leave_wal", drives)
            place(building, drives)
    finally:
        release_writer_lock(lock)
    logger.info("Drives of a session read into tables of KT", path=str(drives))


def _mend_if_broken(path: Path, thorough: bool) -> bool:
    mark = file_mark(path)
    if mark is None or not path.is_file():
        return False
    try:
        if thorough:
            broken = live_store_for(path) is None and is_damaged(path)
        else:
            broken = looks_broken(path)
        if not broken or (not is_database(path) and sound_older_file(path) is None):
            return False
        while True:
            with replacing(path, lambda: not _is_mended(path, mark)) as alone:
                if alone:
                    return _mend_locked(path, mark)
            if _is_mended(path, mark):
                return True
            if live_store_for(path) is not None:
                return False
            time.sleep(_PAUSE)
    except sqlite3.Error as exc:
        if is_corruption(exc):
            raise
        # Whoever opens the file next meets the same error and tells of it.
        logger.warning("Session file not looked at", path=str(path), error=str(exc))
        return False


def _is_mended(path: Path, mark: FileMark) -> bool:
    """Whether somebody else has put a whole file there since ``mark``."""
    return file_mark(path) != mark and not looks_broken(path)


def _mend_locked(path: Path, mark: FileMark) -> bool:
    lock = _lock_to_mend(path, mark)
    if lock is None:
        return True
    try:
        if not is_damaged(path):
            return file_mark(path) != mark
        return _mend(path)
    finally:
        release_writer_lock(lock)


def _lock_to_mend(path: Path, mark: FileMark) -> FileLock | None:
    """The writer lock of ``path``; None when another program has mended it by then."""
    start = time.monotonic()
    while True:
        try:
            return acquire_writer_lock(str(path))
        except SessionLockedError:
            if _is_mended(path, mark):
                return None
            limit = _MEND_WAIT if is_being_built(path) else _MEND_START
            if time.monotonic() - start > limit:
                raise
        time.sleep(_PAUSE)


def _mend(path: Path) -> bool:
    _undo_stopped(path)
    discard_abandoned(path)
    left, building = building_name(path), building_name(path)
    is_whole = has_tables_of_others(path)
    with ExitStack() as cleanup:
        cleanup.callback(discard, building)
        cleanup.callback(discard, left)
        if is_whole:
            rows = read_into_own_tables(path, left)
            _swap(left, path, _aside_name(path))
            logger.info("Session read into tables of KT", path=str(path), rows=rows)
            return True
        rows = salvage(path, left)
        from_old = _from_older_file(path, building, left)
        if from_old:
            _lay_over(left, building)
        elif rows:
            replace_file(left, building)
        else:
            return False
        aside = _aside_name(path)
        finish_mended(building, aside, from_old=from_old)
        _swap(building, path, aside)
    logger.warning("Damaged session file replaced", path=str(path), kept=str(aside))
    return True


def _undo_stopped(path: Path) -> None:
    """Take back what a repair that was stopped in its last step did to ``path``."""
    for aside in damaged_files(path):
        if aside.name.endswith(("-wal", "-shm")) or not aside.samefile(path):
            continue
        wal, kept_wal = wal_path(path), wal_path(aside)
        if kept_wal.exists():
            replace_file(kept_wal, wal)
        aside.unlink()


def _from_older_file(path: Path, building: Path, left: Path) -> bool:
    """Make ``building`` from the older file of the session at ``path``, if there is one.

    ``left`` has the rows of ``path``. What an older KT added to the older file since
    the conversion stays out: that becomes a session of its own.
    """
    older = sound_older_file(path)
    if older is None:
        return False
    source, version = older
    try:
        if is_sound(source):
            copy_database(source, building)
        else:
            salvage(source, building)
        _leave_out_later(building, _taken_over(left, source))
        if version < FORMAT_VERSION:
            convert_copy(source, building, version)
        return True
    except Exception as exc:
        if isinstance(exc, sqlite3.Error) and not is_corruption(exc):
            raise
        logger.warning("Older file not usable", path=str(source), error=str(exc))
        discard(building)
        return False


def _taken_over(left: Path, source: Path) -> dict[str, int] | None:
    """How many events the damaged session took from ``source``; None when unknown."""
    records = read_session_meta(left, keys=(SOURCE_KEY,)).get(SOURCE_KEY)
    record = records.get(source.name) if isinstance(records, dict) else None
    return taken_events(record) if isinstance(record, dict) else None


def _leave_out_later(copy: Path, taken: Mapping[str, int] | None) -> None:
    """Delete the events of ``copy`` past the ``taken`` ones, and what they changed."""
    if taken is None:
        return
    store = SessionStore(copy)
    try:
        _forget_digests(store)
        for name, end in store.event_ends().items():
            first = max(taken.get(name, 0), store.own_start(name))
            if end <= first:
                continue
            for key in scan_keys(store.events, f"{name}:e"):
                if (event_seq(key, name) or 0) >= first:
                    store.events.delete(key)
            # Made again from the events that stay.
            forget_conversation(store, name)
    finally:
        store.close(update_status=False)


def sound_older_file(path: Path) -> tuple[Path, int] | None:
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
        source, into = open_table(rows, table), open_table(target, table)
        try:
            source.enable_auto_pack()
            into.enable_auto_pack()
            copy_rows(source, into, what=table)
        finally:
            dispose(source)
            dispose(into)


def _forget_digests(store: SessionStore) -> None:
    """Delete what was counted over events that are not all there any more."""
    for key in scan_keys(store.state):
        if is_digest_key(key_text(key)):
            store.state.delete(key)


def finish_mended(mended: Path, damaged: Path, *, from_old: bool = False) -> None:
    """Make the parts put together from ``damaged`` one session, with a line about it."""
    store = SessionStore(mended)
    try:
        if from_old:
            store.meta["format_version"] = FORMAT_VERSION
        _forget_digests(store)
        store.forget_pearls_by_others()
        write_missing_turns(store)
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
    data goes with it, so that it is never applied to the new one. Whoever is just
    reading the damaged one is waited for.
    """
    fold_in(building)
    require_whole(building)
    wal, kept_wal = wal_path(path), wal_path(aside)
    _keep(path, aside)
    moved = False
    try:
        if wal.exists():
            _keep(wal, kept_wal)
            remove_file(wal)
            moved = True
        replace_file(building, path)
    except BaseException:
        if moved:
            replace_file(kept_wal, wal)
        else:
            kept_wal.unlink(missing_ok=True)
        aside.unlink()
        raise


def _keep(file: Path, name: Path) -> None:
    """Give ``file`` a second name, or copy it where the disk has no links."""
    try:
        os.link(file, name)
    except OSError:
        run_apart("copy_files", [(str(file), str(name))], True)


def damaged_files(path: Path) -> list[Path]:
    """The files put aside when the session of ``path`` was mended."""
    start = f"{path.name}{ASIDE}"
    return sorted(
        path.with_name(name)
        for name in names_starting(path.parent, start)
        if name.startswith(start)
    )
