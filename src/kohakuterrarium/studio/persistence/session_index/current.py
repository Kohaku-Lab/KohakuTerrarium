"""The entries of a folder's saved sessions as they are now, for who asks once."""

from collections.abc import Collection, Iterable, Iterator
from functools import cached_property
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.persistence.session_index import (
    SessionIndex,
    get_session_index_default,
    open_session_index,
)
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.folding import went_into
from kohakuterrarium.studio.persistence.session_index.only import is_studios
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moment import moment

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
        self._folder = folder

    @cached_property
    def _rows(self) -> dict[str, dict[str, Any]]:
        try:
            rows = list(current_index(self._folder).rows())
        except Exception as error:  # noqa: BLE001 - the files say the same, slower
            logger.warning("Session index not used", error=str(error), exc_info=True)
            rows = []
        return {row["filename"]: row for row in rows}

    def rows(self) -> list[dict[str, Any]]:
        """The rows that the index has."""
        return list(self._rows.values())

    def any_merged(self, names: Collection[str]) -> bool:
        """Whether one of ``names`` was merged into another session."""
        rows = self._rows.values()
        return any(row.get("merged_into") and row.get("name") in names for row in rows)

    def joined_into(self, names: Collection[str]) -> dict[str, str]:
        """The sessions that were joined into one of ``names``, with what a list calls
        each."""
        return {
            row["name"]: SessionIndexEntry.from_dict(row).shown or row["name"]
            for row in went_into(names, self._rows.values())
        }

    def of(self, file: Path) -> SessionIndexEntry | None:
        """The entry of ``file``; None when the file cannot be read."""
        row = self._rows.get(file.name)
        return SessionIndexEntry.from_dict(row) if row else read_entry_from_disk(file)

    def of_user(self, files: Iterable[Path]) -> Iterator[Path]:
        """``files`` without the sessions that Studio began."""
        for file in files:
            row = self._rows.get(file.name)
            if row is None and (saved := self.of(file)) is not None:
                row = saved.to_dict()
            if row is None or not is_studios(row):
                yield file

    def last_active(self, file: Path) -> float | None:
        """When the session in ``file`` was last talked to; None when it does not say."""
        if row := self._rows.get(file.name):
            return moment(row.get("last_active"))
        saved = self.of(file)
        return moment(saved.last_active) if saved else None

    def alone(self, file: Path) -> bool:
        """Whether the index knows that ``file`` is a whole row of a list by itself."""
        row = self._rows.get(file.name)
        return row is not None and not any(row.get(key) for key in _WITH_OTHERS)


__all__ = ["CurrentEntries", "current_index"]
