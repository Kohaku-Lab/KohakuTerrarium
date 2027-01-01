"""Read the rows that are left in a damaged session file (blocking)."""

from pathlib import Path

from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES, TABLES_SQL
from kohakuterrarium.session.vault.apart.process import run_apart
from kohakuterrarium.session.vault.pages import SESSION_PAGE_SIZE


def salvage(source: Path, target: Path) -> int:
    """Copy every readable row of ``source`` into the new file ``target``.

    Returns how many there were. ``source`` is only read. An error that is no damage,
    such as a file locked just now, ends it: rows that are there must not be missed.
    """
    return run_apart("salvage", source, target, TABLE_NAMES, SESSION_PAGE_SIZE)


def read_into_own_tables(source: Path, target: Path, script: str = TABLES_SQL) -> int:
    """Copy every row of ``source``, which is whole, into the new file ``target`` with the
    tables that ``script`` makes; how many there were."""
    return run_apart("read_into", source, target, script, SESSION_PAGE_SIZE)
