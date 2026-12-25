"""The rows that an index of another version leaves to the one that takes its place.

A list shows them until every session file is read anew.
"""

from pathlib import Path

from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.session.vault.library import KVault
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# No file has this size: a row with it is read anew by the next look at the files.
NOT_READ = -1


def older_entries(sidecar: Path) -> list[SessionIndexEntry]:
    """The entries in ``sidecar`` that can be shown as they are; none when it is unreadable."""
    try:
        table = KVault(str(sidecar), table="entries")
    except Exception as error:  # noqa: BLE001 - the files say the same, slower
        logger.info("rows of the older session index not read", error=str(error))
        return []
    try:
        rows = [row for _, row in read_prefix(table, what="index entry")]
    except Exception as error:  # noqa: BLE001 - as above
        logger.info("rows of the older session index not read", error=str(error))
        return []
    finally:
        dispose(table)
    return [entry for row in rows if (entry := _as_shown(row))]


def _as_shown(row: object) -> SessionIndexEntry | None:
    """A row without what only its own version can go on with."""
    if not isinstance(row, dict):
        return None
    kept = {**row, "file_size": NOT_READ, "heard": {}, "_search_rowid": 0}
    try:
        entry = SessionIndexEntry.from_dict(kept)
        entry.to_search_columns()
    except (TypeError, ValueError, AttributeError):
        return None
    return entry


__all__ = ["older_entries"]
