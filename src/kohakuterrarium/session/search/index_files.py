"""Where the search index of a session is, for who names, reads or removes it."""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.search.tables.stored_vectors import TABLE as VECTORS
from kohakuterrarium.session.search.tables.stored_vectors import (
    MODEL_KEY,
    SEALS_KEY,
    has_vectors,
)
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.utils.file.share import on_this_computer
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FOLDER = ".kt-search"
_ENDINGS = ("", "-wal", "-shm")


def index_file(session: str | Path) -> Path:
    """The index of a session, one for all the formats its file is in."""
    session = Path(session)
    folder = on_this_computer(session.parent)
    return folder / FOLDER / f"{lasting_path(session.name)}.search"


def index_files(session: str | Path) -> list[Path]:
    """What there is of the index of a session."""
    file = index_file(session)
    beside = (file.with_name(file.name + ending) for ending in _ENDINGS)
    return [path for path in beside if path.exists()]


def remove_index(session: str | Path) -> None:
    """Delete the index of a session; one that is in use stays."""
    for path in index_files(session):
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            logger.warning("Search index not removed", path=str(path), error=str(error))


def model_of(session: str | Path) -> tuple[dict[str, Any], Any] | None:
    """The embedding settings the vectors beside a session were made with last, and the
    seals that say by which KT."""
    found = _read(session, lambda table: (table.get(MODEL_KEY), table.get(SEALS_KEY)))
    return (found[0], found[1] or {}) if found and isinstance(found[0], dict) else None


def has_vectors_beside(session: str | Path) -> bool:
    """Whether the index beside a session holds vectors."""
    return bool(_read(session, lambda table: has_vectors(table.get)))


def _read(session: str | Path, ask: Any) -> Any:
    """What ``ask`` finds in the table of vectors, None when it cannot be read."""
    file = index_file(session)
    if not file.exists():
        return None
    try:
        table = open_read_table_or_absent(file, VECTORS, snapshot=True)
    except Exception as error:  # noqa: BLE001 - the next search makes it anew
        logger.warning("Search index not read", path=str(file), error=str(error))
        return None
    try:
        return ask(table)
    finally:
        table.close()


__all__ = [
    "FOLDER",
    "has_vectors_beside",
    "index_file",
    "index_files",
    "model_of",
    "remove_index",
]
