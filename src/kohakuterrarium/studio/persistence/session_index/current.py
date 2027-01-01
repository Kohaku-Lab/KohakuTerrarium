"""The entries of a folder's saved sessions as they are now, for who asks once."""

from collections.abc import Collection, Iterable, Iterator
from functools import cached_property
from pathlib import Path
from typing import Any

from kohakuterrarium.session.given import is_only_a_pearl
from kohakuterrarium.session.machines.holder import REMOVED_KEY
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY, merged_into
from kohakuterrarium.studio.persistence.listed.rows import last_active_in
from kohakuterrarium.studio.persistence.session_index import (
    SessionIndex,
    get_session_index_default,
    has_session_index,
    open_session_index,
)
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.folding import (
    is_inside,
    went_into,
)
from kohakuterrarium.studio.persistence.session_index.only import is_studios
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    is_unchanged,
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.persistence.viewer.paths import canonical_files
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moment import moment

logger = get_logger(__name__)

# So many files are read sooner than the index is opened.
_FEW = 8
_WITH_OTHERS = ("merged_into", "team", "removed_from", "workers", "damage", "given")


def current_index(folder: Path) -> SessionIndex:
    """The index of ``folder`` after a look at what changed (blocking).

    A row of a session on another machine may lack what was said last.
    The first look of a process is the one that opening it takes.
    """
    looked = open_session_index(folder)._startup_reconciled
    index = get_session_index_default(folder)
    if looked:
        reconcile_guarded(folder, index, full_rescan=False, leave_talk=True)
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
        """Whether one of ``names`` was merged into another session, or removed from one."""
        rows = self._rows.values()
        return any(is_inside(row) and row.get("name") in names for row in rows)

    def joined_into(self, names: Collection[str]) -> dict[str, str]:
        """The sessions that were joined into one of ``names``, with what a list calls
        each: nothing for one that was removed from it, which is no session of its own.
        It does not wait for the first look at all files."""
        rows = self._rows_so_far()
        if rows is None:
            rows = self._rows.values()
        return {
            row["name"]: (
                ""
                if row.get("removed_from")
                else SessionIndexEntry.from_dict(row).shown or row["name"]
            )
            for row in went_into(names, rows)
        }

    def _rows_so_far(self) -> list[dict[str, Any]] | None:
        """The rows there are while the first look at the files is not over, else None;
        of the files that it has not reached only those of merged and removed sessions.
        """
        known: set[str] = set()
        rows = []
        try:
            index = open_session_index(self._folder)
            if index._startup_reconciled or index.reads_behind:
                return None
            for row in index.rows():
                known.add(row["filename"])
                rows.append(row)
        except Exception as error:  # noqa: BLE001 - the files say the same, slower
            logger.warning("Session index not used", error=str(error), exc_info=True)
        for found in canonical_files(self._folder):
            if found.name in known:
                continue
            try:
                meta = read_session_meta(found.path, keys=(SUCCESSOR_KEY, REMOVED_KEY))
                inside = merged_into(meta) or meta.get(REMOVED_KEY)
                entry = read_entry_from_disk(found.path) if inside else None
            except Exception as error:  # noqa: BLE001 - one file holds up no deletion
                logger.info("A session was not asked", error=str(error))
                continue
            if entry is not None:
                rows.append(entry.to_dict())
        return rows

    def _row(self, file: Path) -> dict[str, Any] | None:
        """What the index has of ``file``."""
        return self._rows.get(file.name)

    def of(self, file: Path) -> SessionIndexEntry | None:
        """The entry of ``file``; None when the file cannot be read."""
        row = self._row(file)
        return SessionIndexEntry.from_dict(row) if row else read_entry_from_disk(file)

    def of_user(self, files: Iterable[Path]) -> Iterator[Path]:
        """``files`` without the sessions that Studio began, and without the pearls that
        somebody gave: a person goes on with neither."""
        for file in files:
            row = self._row(file)
            if row is None and (saved := self.of(file)) is not None:
                row = saved.to_dict()
            if row is None or not (is_studios(row) or is_only_a_pearl(row)):
                yield file

    def last_active(self, file: Path) -> float | None:
        """When the session in ``file`` was last talked to; None when it does not say."""
        if row := self._row(file):
            return moment(row.get("last_active"))
        saved = self.of(file)
        return moment(saved.last_active) if saved else None

    def alone(self, file: Path) -> bool:
        """Whether the index knows that ``file`` is a whole row of a list by itself."""
        row = self._row(file)
        return row is not None and not any(row.get(key) for key in _WITH_OTHERS)


class EntriesSoFar(CurrentEntries):
    """The entries for who needs few of them: the index is used as it is, without a look at
    what changed, and only for files that are as they were when it read them. Any other
    file is read itself."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self._asked: set[Path] = set()

    @cached_property
    def _rows(self) -> dict[str, dict[str, Any]]:
        try:
            if has_session_index(self._folder):
                index = open_session_index(self._folder)
                return {row["filename"]: row for row in index.rows()}
        except Exception as error:  # noqa: BLE001 - the files say the same, slower
            logger.warning("Session index not used", error=str(error), exc_info=True)
        return {}

    def _row(self, file: Path) -> dict[str, Any] | None:
        self._asked.add(file)
        if len(self._asked) <= _FEW:
            return None
        row = super()._row(file)
        # The row of a damaged file has what was known before.
        if row is None or row.get("damage"):
            return None
        return row if is_unchanged(row, file) else None

    def last_active(self, file: Path) -> float | None:
        if row := self._row(file):
            return moment(row.get("last_active"))
        return last_active_in(file)


__all__ = ["CurrentEntries", "EntriesSoFar", "current_index"]
