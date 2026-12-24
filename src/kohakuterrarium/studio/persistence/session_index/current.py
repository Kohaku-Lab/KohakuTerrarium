"""The entries of a folder's saved sessions as they are now, for who asks once."""

from pathlib import Path

from kohakuterrarium.studio.persistence.session_index import (
    SessionIndex,
    get_session_index_default,
    open_session_index,
)
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_WITH_OTHERS = ("merged_into", "team", "workers", "damage", "given")


def current_index(folder: Path) -> SessionIndex:
    """The index of ``folder`` after a look at what changed (blocking).

    The first look of a process is the one that opening it takes.
    """
    looked = open_session_index(folder)._startup_reconciled
    index = get_session_index_default(folder)
    if looked:
        reconcile_guarded(folder, index, full_rescan=False)
    return index


class CurrentEntries:
    """The entry of any saved session in ``folder``, from the index where it has it."""

    def __init__(self, folder: Path) -> None:
        try:
            rows = list(current_index(folder).rows())
        except Exception as error:  # noqa: BLE001 - the files say the same, slower
            logger.warning("Session index not used", error=str(error), exc_info=True)
            rows = []
        self._rows = {row["filename"]: row for row in rows}

    def of(self, file: Path) -> SessionIndexEntry | None:
        """The entry of ``file``; None when the file cannot be read."""
        row = self._rows.get(file.name)
        return SessionIndexEntry.from_dict(row) if row else read_entry_from_disk(file)

    def alone(self, file: Path) -> bool:
        """Whether the index knows that ``file`` is a whole row of a list by itself."""
        row = self._rows.get(file.name)
        return row is not None and not any(row.get(key) for key in _WITH_OTHERS)


__all__ = ["CurrentEntries", "current_index"]
