"""The file that the index of a session folder is in (blocking).

It is the one at ``home``, or one beside that while another program holds an index of
another version there. The rows of such an index are shown until every session file is
read anew.
"""

import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path
from typing import Any

from kohakuterrarium.session.search.query import WORDS
from kohakuterrarium.session.vault.handles import dispose, let_go
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.session.vault.library import Vault, open_table
from kohakuterrarium.session.vault.pages import PAGE_SIZE
from kohakuterrarium.studio.persistence.session_index.entry import (
    SCHEMA_VERSION,
    SEARCH_COLUMNS,
    SessionIndexEntry,
)
from kohakuterrarium.utils.file.computer import unreadable_for_room
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# No file has this size: a row with it is read anew by the next look at the files.
NOT_READ = -1
_COMPANIONS = ("", "-wal", "-shm")


@dataclass(frozen=True)
class IndexFile:
    """Where an index is opened, and what the one before leaves to it."""

    path: Path
    # Whether an index of another version was there before.
    replaces_older: bool = False
    older: list[SessionIndexEntry] = field(default_factory=list)


def file_for(home: Path) -> IndexFile:
    """The file for an index of this version, which is there or can be made.

    An index of another version at ``home`` is deleted. While that is held by somebody
    the file is one beside it, which the first opening after that moves to ``home``.
    Raises when only the full disk keeps a file from being read.
    """
    version, is_ours = _look_into(home) if home.exists() else (None, False)
    if is_ours:
        for other in _beside(home):
            _delete(other)
        return IndexFile(home)
    own = _own_beside(home)
    others = [other for other in _beside(home) if other != own]
    known: dict[str, SessionIndexEntry] = {}
    if not own.exists():
        for file in (*others, home) if version is not None else others:
            known |= {entry.filename: entry for entry in older_entries(file)}
    for other in others:
        _delete(other)
    is_free = _delete(home)
    if own.exists():
        return IndexFile(home if is_free and _moved(own, home) else own)
    if not is_free:
        logger.warning(
            "Another program holds the session index of another KT: a new one is "
            "made beside it",
            path=str(own),
            held=str(home),
        )
    path = home if is_free else own
    return IndexFile(path, version is not None, list(known.values()))


def has_index(home: Path) -> bool:
    """Whether there is an index, at ``home`` or beside it."""
    return home.exists() or any(_beside(home))


def is_of_now(meta: dict[str, Any]) -> bool:
    """Whether an index with these rows of ``meta`` says to be laid out as today."""
    columns = meta.get("search_columns")
    return meta.get("schema_version") == SCHEMA_VERSION and (
        isinstance(columns, list) and columns == list(SEARCH_COLUMNS)
    )


def _beside(home: Path) -> Iterator[Path]:
    """The files of indexes beside ``home``."""
    return home.parent.glob(f"{home.stem}.*{home.suffix}")


def _own_beside(home: Path) -> Path:
    """The file beside ``home`` for an index of this version: one that has it or none."""
    for number in count(1):
        ending = f".{SCHEMA_VERSION}" + (f"-{number}" if number > 1 else "")
        file = home.with_suffix(ending + home.suffix)
        if not file.exists() or _look_into(file)[1] or _delete(file):
            return file


def _look_into(file: Path) -> tuple[Any, bool]:
    """The version that ``file`` names, and whether its tables are those of today.

    A table is asked itself: a file may name a version that it was never made for. One
    that names none and has no entries is just being made.
    """
    vault = None
    try:
        vault = Vault(file, page_size=PAGE_SIZE)
        table = vault.kv("meta")
        meta = {
            key: table.get(key, None) for key in ("schema_version", "search_columns")
        }
        version = meta["schema_version"]
        is_new = not any(meta.values()) and not len(vault.kv("entries"))
        is_ours = (is_new or is_of_now(meta)) and _has_columns(vault)
    except Exception as exc:  # noqa: BLE001 - the session files have it all
        if unreadable_for_room(exc, file.parent):
            raise
        logger.warning("Session index not readable", path=str(file), error=str(exc))
        return None, False
    finally:
        _close(vault, file)
    if not is_ours:
        logger.info(
            "Session index of another KT",
            stored_version=version,
            current_version=SCHEMA_VERSION,
            stored_columns=meta["search_columns"],
            path=str(file),
        )
    return version, is_ours


def _has_columns(vault: Vault) -> bool:
    """Whether the full-text table has every column that is written today."""
    search = vault.text("search", list(SEARCH_COLUMNS), words=WORDS)
    try:
        search.search(f"{{{' '.join(SEARCH_COLUMNS)}}} : x", 1, escape=False)
    except Exception as exc:
        if "no such column" in str(exc):
            return False
        raise
    return True


def _close(vault: Vault | None, file: Path) -> None:
    if vault is None:
        return
    try:
        dispose(vault)
    except Exception as exc:  # noqa: BLE001 - nothing was written
        logger.warning("Session index not closed", path=str(file), error=str(exc))
        let_go(vault)


def _delete(file: Path) -> bool:
    """Delete an index; False, and nothing is changed, while another program holds it."""
    for ending in _COMPANIONS:
        try:
            Path(f"{file}{ending}").unlink(missing_ok=True)
        except OSError as exc:
            logger.info("Session index stays", path=str(file), error=str(exc))
            return False
    return True


def _moved(file: Path, home: Path) -> bool:
    """Put the index ``file`` at ``home``, where none is; False while somebody uses it."""
    if any(Path(f"{file}{ending}").exists() for ending in _COMPANIONS[1:]):
        return False
    try:
        os.rename(file, home)
    except OSError as exc:
        logger.info("Session index stays", path=str(file), error=str(exc))
    return home.exists()


def older_entries(sidecar: Path) -> list[SessionIndexEntry]:
    """The entries in ``sidecar`` that can be shown as they are; none when it is unreadable."""
    try:
        table = open_table(sidecar, "entries")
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


__all__ = ["IndexFile", "file_for", "has_index", "is_of_now", "older_entries"]
