"""A copy of a session file for another machine, without what need not go along."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from kohakuterrarium.session.vault.library import open_table

from kohakuterrarium.session.building import building_name, discard, discard_abandoned
from kohakuterrarium.session.migrations.v4.copying import copy_database
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.discovery import IN_BESIDE
from kohakuterrarium.session.store.records.allowed import forget_allowed
from kohakuterrarium.session.store.records.conversation.lines import RUN_PREFIX
from kohakuterrarium.session.store.records.private_fields import drop_private
from kohakuterrarium.session.store.records.run_facts import line_of
from kohakuterrarium.session.store.records.secret_rows import (
    MOVED_KEY,
    drop_secrets,
    has_secrets,
)
from kohakuterrarium.session.vault.apart.process import connect_private, run_apart
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.session.vault.whole import needs_its_log

# As much as this of the conversations goes along with the session.
_LITTLE_BYTES = 1024 * 1024
_SETTINGS = ("meta", "state")


def without_runs(path: Path) -> Path | None:
    """A copy of the session at ``path`` without the conversations of its sub-agents.

    None when they are too small to matter. The metadata of each run stays, and so do
    the side conversations of the user, which can go on. The caller deletes the copy
    with :func:`discard`. Reads and writes files.
    """
    left_out = _conversations(path)
    if not left_out:
        return None
    # A name of its own: a conversion or a repair may be building ``path`` itself.
    light = path.with_name(f"light-{path.name}")
    discard_abandoned(light)
    copy, packed = building_name(light), building_name(light)
    try:
        copy_database(path, copy)
        with closing(connect_private(copy, isolation_level=None)) as db:
            db.execute("BEGIN")
            for table, first, last in left_out:
                rows = f"DELETE FROM {table} WHERE key BETWEEN ? AND ?"
                db.execute(rows, (first, last))
            db.execute("COMMIT")
            db.execute("VACUUM INTO ?", (str(packed),))
        return packed
    except BaseException:
        discard(packed)
        raise
    finally:
        discard(copy)


def whole_copy(path: Path) -> Path | None:
    """A copy of the session at ``path`` when its file alone lacks something.

    None when the file can be sent as it is. The caller deletes the copy with
    :func:`discard`. Reads and writes files.
    """
    live = live_store_for(path)
    if live is not None:
        live.flush()
    return own_copy(path) if needs_its_log(path) else None


def own_copy(path: Path) -> Path:
    """A copy of the session at ``path`` as it is now, also of one that is open.

    The caller deletes it with :func:`discard`. Reads and writes files.
    """
    copy = building_name(path.with_name(f"whole-{path.name}"))
    try:
        copy_database(path, copy)
    except BaseException:
        discard(copy)
        raise
    return copy


def copy_for_others(path: Path) -> Path:
    """:func:`own_copy` for whoever gets the file: no secret is in it, nor was.

    Settings that an earlier KT wrote have marks in their place then. What the user
    allowed for the session is not in it either, nor what agents of plugins did beside
    its creatures: it can hold words of other sessions and of what a plugin remembers.
    Nor is what the provider of a package keeps on the messages for itself.
    """
    copy = own_copy(path)
    packed = building_name(path.with_name(f"clean-{path.name}"))
    try:
        with closing(connect_private(copy)) as db, db:
            forget_allowed(copy, db)
            left_out = _forget_beside(db)
        left_out = drop_private(copy) or left_out
        if not left_out and not _has_secrets(copy):
            return copy
        for name in _SETTINGS:
            table = open_table(copy, name)
            try:
                table.enable_auto_pack()
                drop_secrets(table)
                if name == "meta":
                    table.delete(MOVED_KEY)
            finally:
                dispose(table)
        with closing(connect_private(copy, isolation_level=None)) as db:
            db.execute("VACUUM INTO ?", (str(packed),))
    except BaseException:
        discard(packed)
        discard(copy)
        raise
    discard(copy)
    return packed


def _forget_beside(db: sqlite3.Connection) -> bool:
    """Take the records of agents beside creatures out of ``db``; whether it had some."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'events'").fetchone():
        return False
    found = "DELETE FROM {} WHERE instr(CAST(key AS TEXT), ?)"
    gone = [
        db.execute(found.format(table), (IN_BESIDE,)).rowcount
        for table in ("events", "state")
    ]
    return any(gone)


def _has_secrets(copy: Path) -> bool:
    tables: list[Any] = []
    try:
        for name in _SETTINGS:
            tables.append(open_read_table_or_absent(copy, name, snapshot=True))
        return has_secrets(*tables)
    finally:
        for table in tables:
            dispose(table)


def _conversations(path: Path) -> list[tuple[str, bytes, bytes]]:
    """What can stay here, as tables with the first and the last key of some rows; none
    when that is little."""
    store = SessionStore.open_readonly(path)
    try:
        keys = store.subagent_keys()
        metas = store.subagent_metas(keys) if keys else {}
    finally:
        store.close(update_status=False)
    found = []
    for key, meta in metas.items():
        if meta.get("audience") == "user":
            continue
        whole = f"{key.prefix}:conversation".encode()
        found.append(("subagents", whole, whole))
        if line := line_of(meta):
            rows = f"{RUN_PREFIX}{line}:"
            # The numbers of the rows are digits.
            found.append(("messages", f"{rows}0".encode(), f"{rows}:".encode()))
    if not found:
        return []
    size = "SELECT total(length(value)) FROM {} WHERE key BETWEEN ? AND ?"
    sizes = run_apart("read", path, [(size.format(t), *ends) for t, *ends in found])
    total = sum(length for rows in sizes for (length,) in rows)
    return found if total > _LITTLE_BYTES else []


__all__ = ["copy_for_others", "discard", "own_copy", "whole_copy", "without_runs"]
